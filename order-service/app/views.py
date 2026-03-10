import os
from decimal import Decimal

import requests
from requests import RequestException
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Order
from .serializers import OrderSerializer


CART_SERVICE_URLS = [
	os.getenv("CART_SERVICE_URL", "http://127.0.0.1:8003"),
	os.getenv("CART_SERVICE_FALLBACK_URL", "http://cart-service:8000"),
]
PAY_SERVICE_URLS = [
	os.getenv("PAY_SERVICE_URL", "http://127.0.0.1:8005"),
	os.getenv("PAY_SERVICE_FALLBACK_URL", "http://pay-service:8000"),
]
SHIP_SERVICE_URLS = [
	os.getenv("SHIP_SERVICE_URL", "http://127.0.0.1:8006"),
	os.getenv("SHIP_SERVICE_FALLBACK_URL", "http://ship-service:8000"),
]
REQUEST_TIMEOUT_SECONDS = 5


def _json_or_fallback(response):
	try:
		return response.json()
	except ValueError:
		return {"raw": response.text}


def _call_service(method, urls, path, payload=None):
	last_error = "service unavailable"

	for base_url in dict.fromkeys(urls):
		service_url = f"{base_url.rstrip('/')}{path}"
		try:
			response = requests.request(
				method,
				service_url,
				json=payload,
				timeout=REQUEST_TIMEOUT_SECONDS,
			)
			return response.status_code, _json_or_fallback(response), ""
		except RequestException as exc:
			last_error = str(exc)

	return 0, {}, last_error


def _to_decimal(value) -> Decimal:
	return Decimal(str(value or "0"))


def _clear_cart_items(customer_id: int, items):
	"""Best-effort: set quantity = 0 cho từng item trong giỏ để xóa sau khi đặt hàng thành công."""
	for item in items or []:
		item_id = item.get("id")
		if not item_id:
			continue

		for base_url in dict.fromkeys(CART_SERVICE_URLS):
			try:
				response = requests.patch(
					f"{base_url.rstrip('/')}/carts/items/{item_id}/",
					json={"quantity": 0},
					timeout=REQUEST_TIMEOUT_SECONDS,
				)
				# Nếu một endpoint xử lý được thì bỏ qua fallback còn lại
				if response.status_code in (200, 204):
					break
			except RequestException:
				continue


class OrderCreate(APIView):
	def post(self, request, customer_id):
		payment_method = request.data.get("payment_method")
		shipping_method = request.data.get("shipping_method")
		shipping_address = request.data.get("shipping_address", "")

		if not payment_method or not shipping_method:
			return Response(
				{"error": "payment_method and shipping_method are required"},
				status=status.HTTP_400_BAD_REQUEST,
			)

		cart_status, cart_data, cart_error = _call_service(
			"GET",
			CART_SERVICE_URLS,
			f"/carts/{customer_id}/",
		)

		if cart_status != 200:
			return Response(
				{
					"error": "Could not read customer cart",
					"details": cart_error or cart_data,
				},
				status=status.HTTP_502_BAD_GATEWAY,
			)

		items = cart_data.get("items", [])
		if not items:
			return Response(
				{"error": "Cart is empty"},
				status=status.HTTP_400_BAD_REQUEST,
			)

		total_amount = _to_decimal(cart_data.get("total_amount"))
		if total_amount <= 0:
			total_amount = sum(_to_decimal(item.get("line_total")) for item in items)

		order = Order.objects.create(
			customer_id=customer_id,
			total_amount=total_amount,
			payment_method=payment_method,
			shipping_method=shipping_method,
			shipping_address=shipping_address,
			status=Order.STATUS_PROCESSING,
			items=items,
		)

		payment_status, payment_data, payment_error = _call_service(
			"POST",
			PAY_SERVICE_URLS,
			"/payments/",
			{
				"order_id": order.id,
				"customer_id": customer_id,
				"amount": str(total_amount),
				"method": payment_method,
			},
		)

		if payment_status not in (200, 201):
			order.status = Order.STATUS_FAILED
			order.payment_status = "failed"
			order.save(update_fields=["status", "payment_status"])
			return Response(
				{
					"error": "Payment failed",
					"details": payment_error or payment_data,
					"order": OrderSerializer(order).data,
				},
				status=status.HTTP_502_BAD_GATEWAY,
			)

		shipping_status, shipping_data, shipping_error = _call_service(
			"POST",
			SHIP_SERVICE_URLS,
			"/shipments/",
			{
				"order_id": order.id,
				"customer_id": customer_id,
				"method": shipping_method,
				"address": shipping_address,
			},
		)

		if shipping_status not in (200, 201):
			order.status = Order.STATUS_FAILED
			order.payment_status = payment_data.get("status", "success")
			order.shipping_status = "failed"
			order.payment_id = payment_data.get("id")
			order.save(
				update_fields=["status", "payment_status", "shipping_status", "payment_id"]
			)
			return Response(
				{
					"error": "Shipping creation failed",
					"details": shipping_error or shipping_data,
					"order": OrderSerializer(order).data,
					"payment": payment_data,
				},
				status=status.HTTP_502_BAD_GATEWAY,
			)

		order.status = Order.STATUS_COMPLETED
		order.payment_status = payment_data.get("status", "success")
		order.shipping_status = shipping_data.get("status", "created")
		order.payment_id = payment_data.get("id")
		order.shipping_id = shipping_data.get("id")
		order.save(
			update_fields=[
				"status",
				"payment_status",
				"shipping_status",
				"payment_id",
				"shipping_id",
			]
		)

		# Sau khi đơn đã tạo thành công, xóa các item trong giỏ hàng
		_clear_cart_items(customer_id, items)

		return Response(
			{
				"order": OrderSerializer(order).data,
				"payment": payment_data,
				"shipping": shipping_data,
			},
			status=status.HTTP_201_CREATED,
		)


class OrderDetail(APIView):
	def get(self, request, order_id):
		order = Order.objects.filter(id=order_id).first()
		if not order:
			return Response({"error": "Order not found"}, status=status.HTTP_404_NOT_FOUND)

		return Response(OrderSerializer(order).data)

	def patch(self, request, order_id):
		order = Order.objects.filter(id=order_id).first()
		if not order:
			return Response({"error": "Order not found"}, status=status.HTTP_404_NOT_FOUND)

		# Cho phép cập nhật một số trường quản lý cơ bản, ví dụ status
		allowed_fields = {"status", "payment_status", "shipping_status"}
		payload = {k: v for k, v in request.data.items() if k in allowed_fields}
		if not payload:
			return Response({"error": "No updatable fields provided"}, status=status.HTTP_400_BAD_REQUEST)

		serializer = OrderSerializer(order, data=payload, partial=True)
		if not serializer.is_valid():
			return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

		serializer.save()
		return Response(serializer.data)

	def put(self, request, order_id):
		return self.patch(request, order_id)


class OrderList(APIView):
	def get(self, request):
		qs = Order.objects.all().order_by("-created_at")
		status_filter = request.query_params.get("status")
		if status_filter:
			qs = qs.filter(status=status_filter)

		customer_id = request.query_params.get("customer_id")
		if customer_id:
			try:
				customer_id = int(customer_id)
			except (TypeError, ValueError):
				return Response(
					{"error": "customer_id must be an integer"},
					status=status.HTTP_400_BAD_REQUEST,
				)
			qs = qs.filter(customer_id=customer_id)

		return Response(OrderSerializer(qs, many=True).data)


class BookStats(APIView):
	def get(self, request):
		stats = {}

		for order in Order.objects.filter(status=Order.STATUS_COMPLETED).order_by("id"):
			for item in order.items or []:
				book_id = item.get("book_id")
				if not book_id:
					continue

				title = item.get("title") or f"Book #{book_id}"
				try:
					quantity = int(item.get("quantity") or 0)
				except (TypeError, ValueError):
					quantity = 0

				line_total = _to_decimal(item.get("line_total"))

				if book_id not in stats:
					stats[book_id] = {
						"book_id": book_id,
						"title": title,
						"total_quantity": 0,
						"total_revenue": _to_decimal("0"),
						"order_count": 0,
					}

				entry = stats[book_id]
				entry["total_quantity"] += quantity
				entry["total_revenue"] += line_total
				entry["order_count"] += 1

		results = list(stats.values())
		for entry in results:
			entry["total_revenue"] = str(entry["total_revenue"].quantize(Decimal("0.01")))

		results.sort(
			key=lambda x: (
				-x["total_quantity"],
				-_to_decimal(x["total_revenue"]),
			),
		)

		return Response(results)

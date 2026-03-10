FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_REQUIRE_HASHES=0 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY comment-rate-service/ /app/

RUN python -m pip install --isolated --no-cache-dir \
    "Django==5.2.12" \
    djangorestframework \
    drf-spectacular \
    requests

EXPOSE 8007

CMD ["sh", "-c", "python manage.py migrate && python manage.py runserver 0.0.0.0:8007"]

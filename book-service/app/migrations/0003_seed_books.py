from decimal import Decimal

from django.db import migrations


BOOKS = [
    {
        "title": "Clean Code",
        "author": "Robert C. Martin",
        "price": Decimal("245000.00"),
        "stock": 30,
        "promotion_percent": Decimal("10.00"),
    },
    {
        "title": "The Pragmatic Programmer",
        "author": "Andrew Hunt, David Thomas",
        "price": Decimal("279000.00"),
        "stock": 24,
        "promotion_percent": Decimal("5.00"),
    },
    {
        "title": "Design Patterns",
        "author": "Erich Gamma et al.",
        "price": Decimal("315000.00"),
        "stock": 18,
        "promotion_percent": Decimal("12.50"),
    },
    {
        "title": "Refactoring",
        "author": "Martin Fowler",
        "price": Decimal("298000.00"),
        "stock": 20,
        "promotion_percent": Decimal("8.00"),
    },
    {
        "title": "Domain-Driven Design",
        "author": "Eric Evans",
        "price": Decimal("340000.00"),
        "stock": 15,
        "promotion_percent": Decimal("7.50"),
    },
    {
        "title": "Working Effectively with Legacy Code",
        "author": "Michael Feathers",
        "price": Decimal("287000.00"),
        "stock": 16,
        "promotion_percent": Decimal("9.00"),
    },
    {
        "title": "Head First Design Patterns",
        "author": "Eric Freeman, Elisabeth Robson",
        "price": Decimal("256000.00"),
        "stock": 28,
        "promotion_percent": Decimal("6.50"),
    },
    {
        "title": "Introduction to Algorithms",
        "author": "Thomas H. Cormen et al.",
        "price": Decimal("420000.00"),
        "stock": 12,
        "promotion_percent": Decimal("4.00"),
    },
    {
        "title": "Code Complete",
        "author": "Steve McConnell",
        "price": Decimal("332000.00"),
        "stock": 14,
        "promotion_percent": Decimal("11.00"),
    },
    {
        "title": "Cracking the Coding Interview",
        "author": "Gayle Laakmann McDowell",
        "price": Decimal("265000.00"),
        "stock": 22,
        "promotion_percent": Decimal("13.00"),
    },
]


def seed_books(apps, schema_editor):
    Book = apps.get_model("app", "Book")

    for book in BOOKS:
        Book.objects.update_or_create(
            title=book["title"],
            author=book["author"],
            defaults={
                "price": book["price"],
                "stock": book["stock"],
                "promotion_percent": book["promotion_percent"],
            },
        )


def unseed_books(apps, schema_editor):
    Book = apps.get_model("app", "Book")

    for book in BOOKS:
        Book.objects.filter(title=book["title"], author=book["author"]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("app", "0002_book_promotion_percent"),
    ]

    operations = [
        migrations.RunPython(seed_books, unseed_books),
    ]
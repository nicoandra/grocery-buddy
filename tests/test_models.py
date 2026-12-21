from unittest import TestCase

import grocery.models as models
from grocery.models import Product


class ProductTests(TestCase):
    def test_product_keeps_all_s2_fields_and_unknown_values_as_null(self):
        product = Product(store="metro", external_id="p-1", name="Tomates")

        self.assertEqual(
            product.to_dict(),
            {
                "store": "metro",
                "external_id": "p-1",
                "variant_id": None,
                "name": "Tomates",
                "description": None,
                "url": None,
                "image_url": None,
                "price": None,
                "regular_price": None,
                "currency": None,
                "package_quantity": None,
                "package_unit": None,
                "unit_price": None,
                "unit_price_unit": None,
                "available": None,
                "on_sale": None,
                "retrieved_at": None,
            },
        )

    def test_product_preserves_populated_s2_fields(self):
        values = {
            "store": "metro",
            "external_id": "product-1",
            "variant_id": "variant-2",
            "name": "Tomates",
            "description": "Locale",
            "url": "https://example.invalid/products/tomates",
            "image_url": "https://example.invalid/tomates.jpg",
            "price": 4.99,
            "regular_price": 5.99,
            "currency": "CAD",
            "package_quantity": 454,
            "package_unit": "g",
            "unit_price": 10.99,
            "unit_price_unit": "kg",
            "available": True,
            "on_sale": True,
            "retrieved_at": "2026-12-21T12:00:00Z",
        }

        self.assertEqual(Product(**values).to_dict(), values)

    def test_cart_line_serializes_product_and_quantity(self):
        cart_line_type = getattr(models, "CartLine", None)
        self.assertIsNotNone(cart_line_type, "the shared CartLine record should exist")
        if cart_line_type is None:
            return

        product = Product(store="metro", external_id="p-1", name="Tomates")
        cart_line = cart_line_type(product=product, quantity=2)

        self.assertEqual(
            cart_line.to_dict(),
            {"product": product.to_dict(), "quantity": 2},
        )

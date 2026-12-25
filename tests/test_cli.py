import json
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import grocery.models as models
from grocery.adapters import UnsupportedOperation
from grocery.cli import main
from grocery.models import Product, WishlistItem, WishlistRule
from grocery.wishlist import SQLiteWishlistStore


class FakeAdapter:
    store = "metro"

    def __init__(self):
        self.added = []
        self.removed = []
        self.product_requests = []
        self.cart_listed = False
        self.verified = False

    def search(self, query):
        return [Product(store="metro", external_id="fake-1", name=query)]

    def get_product(self, product_id):
        self.product_requests.append(product_id)
        return Product(store="metro", external_id=product_id, name="Fake item")

    def list_cart(self):
        self.cart_listed = True
        return []

    def add_to_cart(self, product_id, quantity):
        self.added.append((product_id, quantity))

    def remove_from_cart(self, product_id):
        self.removed.append(product_id)

    def verify(self):
        self.verified = True
        return {"store": "metro", "status": "UNKNOWN"}


fake_adapter = FakeAdapter()


def run_with_fake_adapter(arguments):
    with patch("grocery.cli.get_adapter", return_value=fake_adapter):
        return main(arguments)


class CliTests(TestCase):
    def test_wishlist_add_saves_next_order_locally_without_using_merchant_adapter(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "wishlist.sqlite3"
            output = StringIO()
            with patch(
                "grocery.cli.get_adapter",
                side_effect=AssertionError("merchant adapter must not be called"),
            ), redirect_stdout(output):
                result = main([
                    "wishlist", "add", "metro", "00123",
                    "--min-qty", "3", "--order", "next-order",
                    "--db", str(database_path),
                ])

            self.assertEqual(result, 0)
            self.assertIn("Saved locally", output.getvalue())
            self.assertIn("metro:00123", output.getvalue())
            self.assertIn("minimum quantity 3", output.getvalue())
            self.assertIn("next-order", output.getvalue())
            self.assertEqual(
                SQLiteWishlistStore(database_path).get_item("metro", "00123"),
                WishlistItem(
                    store="metro",
                    product_code="00123",
                    desired_quantity=3,
                    mode="add_now",
                ),
            )

    def test_wishlist_add_when_in_a_deal_uses_only_matching_identity_rule_defaults(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "wishlist.sqlite3"
            wishlist = SQLiteWishlistStore(database_path)
            exact_rules = (
                WishlistRule(method="history_drop", threshold_percent=Decimal("12")),
            )
            wishlist.add_or_update_item(
                "metro", "00123", 1, mode="when_convenient", rules=exact_rules
            )
            wishlist.remove_item("metro", "00123")
            wishlist.add_or_update_item(
                "duff",
                "00123",
                1,
                mode="when_convenient",
                rules=(WishlistRule(method="history_drop", threshold_percent=Decimal("40")),),
            )
            wishlist.remove_item("duff", "00123")

            output = StringIO()
            with patch(
                "grocery.cli.get_adapter",
                side_effect=AssertionError("merchant adapter must not be called"),
            ), redirect_stdout(output):
                result = main([
                    "wishlist", "add", "metro", "00123",
                    "--min-qty", "5", "--order", "when-in-a-deal",
                    "--db", str(database_path), "--json",
                ])

            self.assertEqual(result, 0)
            payload = json.loads(output.getvalue())
            self.assertEqual(payload["store"], "metro")
            self.assertEqual(payload["product_code"], "00123")
            self.assertEqual(payload["desired_quantity"], 5)
            self.assertEqual(payload["mode"], "when_convenient")
            self.assertEqual(payload["rules"], [exact_rules[0].to_dict()])
            self.assertEqual(
                SQLiteWishlistStore(database_path).get_item("metro", "00123"),
                WishlistItem(
                    store="metro",
                    product_code="00123",
                    desired_quantity=5,
                    mode="when_convenient",
                    rules=exact_rules,
                ),
            )

    def test_wishlist_add_when_in_a_deal_keeps_empty_rules_without_saved_defaults(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "wishlist.sqlite3"
            output = StringIO()
            with patch(
                "grocery.cli.get_adapter",
                side_effect=AssertionError("merchant adapter must not be called"),
            ), redirect_stdout(output):
                result = main([
                    "wishlist", "add", "metro", "00077",
                    "--min-qty", "2", "--order", "when-in-a-deal",
                    "--db", str(database_path), "--json",
                ])

            self.assertEqual(result, 0)
            payload = json.loads(output.getvalue())
            self.assertEqual(payload["mode"], "when_convenient")
            self.assertEqual(payload["rules"], [])
            self.assertEqual(
                SQLiteWishlistStore(database_path).get_item("metro", "00077"),
                WishlistItem(
                    store="metro",
                    product_code="00077",
                    desired_quantity=2,
                    mode="when_convenient",
                ),
            )

    def test_wishlist_add_help_explains_order_semantics_and_required_quantity(self):
        output = StringIO()
        with redirect_stdout(output):
            with self.assertRaises(SystemExit) as raised:
                main(["wishlist", "add", "--help"])

        self.assertEqual(raised.exception.code, 0)
        help_text = output.getvalue()
        self.assertIn("--min-qty N", help_text)
        self.assertIn("--order {next-order,when-in-a-deal}", help_text)
        self.assertIn("ready immediately", help_text)
        self.assertIn("history-drop", help_text)
        self.assertIn("no thresholds are invented", help_text)
        self.assertIn("--db DB", help_text)

    def test_search_json_uses_fake_products_without_losing_nulls(self):
        output = StringIO()

        with redirect_stdout(output):
            result = run_with_fake_adapter(["search", "tomates", "--store", "metro", "--json"])

        self.assertEqual(result, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload[0]["external_id"], "fake-1")
        self.assertEqual(payload[0]["name"], "tomates")
        self.assertIsNone(payload[0]["price"])

    def test_search_human_output_shows_available_details_for_metro_and_duff(self):
        cases = (
            (
                "metro",
                Product(
                    store="metro",
                    external_id="001234567890",
                    name="Roma tomatoes",
                    price=4.99,
                    regular_price=5.99,
                    currency="CAD",
                    package_quantity=454,
                    package_unit="g",
                    unit_price=1.1,
                    unit_price_unit="100 g",
                    on_sale=True,
                    url="https://metro.example/product/001234567890",
                ),
                (
                    "454 g",
                    "Unit price: CAD 1.1 /100 g",
                    "Regular price: CAD 5.99",
                    "On sale",
                    "Product URL: https://metro.example/product/001234567890",
                ),
            ),
            (
                "duff",
                Product(
                    store="duff",
                    external_id="product-10",
                    variant_id="variant-20",
                    name="Pâté de campagne",
                    description="Pork pâté with herbs.",
                    image_url="https://duff.example/pate.jpg",
                    price=8.5,
                    regular_price=10.0,
                    currency="CAD",
                    available=True,
                    on_sale=True,
                    url="https://duff.example/pate",
                ),
                (
                    "Description: Pork pâté with herbs.",
                    "Variant ID: variant-20",
                    "Regular price: CAD 10",
                    "On sale",
                    "Product URL: https://duff.example/pate",
                    "Image URL: https://duff.example/pate.jpg",
                ),
            ),
        )

        for store, product, expected in cases:
            class SearchAdapter:
                def search(self, query):
                    return [product]

            with self.subTest(store=store):
                output = StringIO()
                with patch("grocery.cli.get_adapter", return_value=SearchAdapter()):
                    with redirect_stdout(output):
                        result = main(["search", "pâté", "--store", store])
                self.assertEqual(result, 0)
                for detail in expected:
                    self.assertIn(detail, output.getvalue())

    def test_product_human_output_keeps_existing_concise_rendering(self):
        product = Product(
            store="metro",
            external_id="p-1",
            name="Tomates",
            description="Full details should not spill into product output.",
            price=4.0,
            currency="CAD",
            available=True,
            package_quantity=454,
            package_unit="g",
            url="https://metro.example/product/p-1",
        )

        class ProductAdapter:
            def get_product(self, product_id):
                return product

        output = StringIO()
        with patch("grocery.cli.get_adapter", return_value=ProductAdapter()):
            with redirect_stdout(output):
                result = main(["product", "metro", "p-1"])
        self.assertEqual(result, 0)
        self.assertEqual(output.getvalue(), "- Tomates [metro:p-1] — CAD 4; available\n")

    def test_store_find_and_set_pickup_dispatch_separately_with_json_results(self):
        class StoreAdapter:
            def __init__(self):
                self.calls = []

            def find_stores(self, postal_code):
                self.calls.append(("find_stores", postal_code))
                return {"postal_code": postal_code, "stores": [{"store_id": "274", "name": "Metro Plouffe Waterloo"}]}

            def set_pickup_store(self, store_id, postal_code):
                self.calls.append(("set_pickup_store", store_id, postal_code))
                return {"store_id": store_id, "store_name": "Metro Plouffe Waterloo", "store_changed": True}

        adapter = StoreAdapter()
        with patch("grocery.cli.get_adapter", return_value=adapter):
            output = StringIO()
            with redirect_stdout(output):
                result = main(["store", "find", "metro", "--postal-code", "G0L 3E0", "--json"])
        self.assertEqual(result, 0)
        self.assertEqual(json.loads(output.getvalue()), {
            "postal_code": "G0L 3E0", "stores": [{"store_id": "274", "name": "Metro Plouffe Waterloo"}]
        })
        self.assertEqual(adapter.calls, [("find_stores", "G0L 3E0")])

        with patch("grocery.cli.get_adapter", return_value=adapter):
            output = StringIO()
            with redirect_stdout(output):
                result = main(["store", "set-pickup", "metro", "274", "--postal-code", "G0L 3E0", "--json"])
        self.assertEqual(result, 0)
        self.assertEqual(json.loads(output.getvalue()), {
            "store_id": "274", "store_name": "Metro Plouffe Waterloo", "store_changed": True
        })
        self.assertEqual(adapter.calls, [
            ("find_stores", "G0L 3E0"),
            ("set_pickup_store", "274", "G0L 3E0"),
        ])

    def test_set_pickup_help_warns_about_cart_wide_effects(self):
        output = StringIO()
        with redirect_stdout(output):
            with self.assertRaises(SystemExit) as raised:
                main(["store", "set-pickup", "--help"])
        self.assertEqual(raised.exception.code, 0)
        self.assertIn("whole cart", output.getvalue())
        self.assertIn("prices", output.getvalue())
        self.assertIn("timeslot", output.getvalue())

    def test_cart_add_dispatches_fake_adapter_and_prints_human_result(self):
        output = StringIO()

        with redirect_stdout(output):
            result = run_with_fake_adapter(["cart", "add", "metro", "fake-1", "--qty", "2"])

        self.assertEqual(result, 0)
        self.assertEqual(fake_adapter.added, [("fake-1", 2)])
        self.assertIn("Cart add completed", output.getvalue())

    def test_product_cart_list_and_verify_commands_dispatch(self):
        for command in (
            ["product", "metro", "fake-2", "--json"],
            ["cart", "list", "metro", "--json"],
            ["verify", "--store", "metro", "--json"],
        ):
            with self.subTest(command=command):
                output = StringIO()
                with redirect_stdout(output):
                    result = run_with_fake_adapter(command)
                self.assertEqual(result, 0)
                json.loads(output.getvalue())

        self.assertEqual(fake_adapter.product_requests, ["fake-2"])
        self.assertTrue(fake_adapter.cart_listed)
        self.assertTrue(fake_adapter.verified)

    def test_cart_remove_dispatches_fake_adapter(self):
        output = StringIO()

        with redirect_stdout(output):
            result = run_with_fake_adapter(["cart", "remove", "metro", "fake-1", "--json"])

        self.assertEqual(result, 0)
        self.assertEqual(fake_adapter.removed, ["fake-1"])
        self.assertEqual(json.loads(output.getvalue())["operation"], "cart_remove")

    def test_cart_list_serializes_and_human_renders_line_quantity(self):
        cart_line_type = getattr(models, "CartLine", None)
        self.assertIsNotNone(cart_line_type, "the shared CartLine record should exist")
        if cart_line_type is None:
            return

        product = Product(
            store="metro",
            external_id="p-1",
            variant_id="v-1",
            name="Tomates",
            description="Full product details belong to search output only.",
            price=4.99,
            regular_price=5.99,
            currency="CAD",
            available=True,
            package_quantity=454,
            package_unit="g",
            unit_price=1.1,
            unit_price_unit="100 g",
            on_sale=True,
            url="https://metro.example/product/p-1",
            image_url="https://metro.example/product/p-1.jpg",
        )
        line = cart_line_type(product=product, quantity=2)

        class CartAdapter:
            def list_cart(self):
                return [line]

        with patch("grocery.cli.get_adapter", return_value=CartAdapter()):
            output = StringIO()
            with redirect_stdout(output):
                result = main(["cart", "list", "metro", "--json"])

        self.assertEqual(result, 0)
        self.assertEqual(
            json.loads(output.getvalue()),
            [{"product": product.to_dict(), "quantity": 2}],
        )

        with patch("grocery.cli.get_adapter", return_value=CartAdapter()):
            output = StringIO()
            with redirect_stdout(output):
                main(["cart", "list", "metro"])
        self.assertEqual(
            output.getvalue(),
            "- Tomates [metro:p-1] — CAD 4.99; available (quantity: 2)\n",
        )

    def test_combined_search_keeps_success_when_one_store_is_unavailable(self):
        def get_store(store):
            if store == "metro":
                return fake_adapter
            raise UnsupportedOperation("duff is offline")

        with patch("grocery.cli.get_adapter", side_effect=get_store):
            output = StringIO()
            with redirect_stdout(output):
                result = main(["search", "tomates", "--json"])

        self.assertEqual(result, 2)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["metro"]["status"], "ok")
        self.assertEqual(payload["metro"]["results"][0]["external_id"], "fake-1")
        self.assertEqual(payload["duff"], {"status": "error", "error": "duff is offline"})

    def test_combined_verify_keeps_success_when_one_store_is_unavailable(self):
        def get_store(store):
            if store == "metro":
                return fake_adapter
            raise UnsupportedOperation("duff is offline")

        with patch("grocery.cli.get_adapter", side_effect=get_store):
            output = StringIO()
            with redirect_stdout(output):
                result = main(["verify", "--json"])

        self.assertEqual(result, 2)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["metro"]["result"]["store"], "metro")
        self.assertEqual(payload["duff"], {"status": "error", "error": "duff is offline"})

    def test_cart_add_preserves_browser_handoff_without_claiming_mutation(self):
        handoff = {
            "status": "requires_browser",
            "url": "https://example.invalid/add?product=p-1",
            "cart_mutated": False,
        }

        class HandoffAdapter:
            def add_to_cart(self, product_id, quantity):
                return handoff

        with patch("grocery.cli.get_adapter", return_value=HandoffAdapter()):
            output = StringIO()
            with redirect_stdout(output):
                result = main(["cart", "add", "metro", "p-1", "--json"])

        self.assertEqual(result, 0)
        self.assertEqual(json.loads(output.getvalue()), handoff)

        with patch("grocery.cli.get_adapter", return_value=HandoffAdapter()):
            output = StringIO()
            with redirect_stdout(output):
                main(["cart", "add", "metro", "p-1"])
        self.assertIn("requires_browser", output.getvalue())
        self.assertIn(handoff["url"], output.getvalue())
        self.assertIn("False", output.getvalue())
        self.assertNotIn("dispatched", output.getvalue().lower())

    def test_missing_adapter_returns_useful_nonzero_error(self):
        error = StringIO()

        with patch(
            "grocery.cli.get_adapter",
            side_effect=UnsupportedOperation("Duff adapter is not available"),
        ), redirect_stderr(error):
            result = main(["product", "duff", "not-available"])

        self.assertEqual(result, 2)
        self.assertIn("Duff adapter is not available", error.getvalue())

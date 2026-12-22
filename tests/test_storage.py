import json
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from grocery.storage import SQLiteMonitorStore

_FIXTURES = Path(__file__).parent / "fixtures" / "metro_mcp"
_CAPTURED_AT = datetime(2025, 1, 2, 3, 4, 5, tzinfo=timezone.utc)


class SQLiteMonitorStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = TemporaryDirectory()
        self.store = SQLiteMonitorStore(Path(self.temporary_directory.name) / "monitor.sqlite3")

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_ingests_favorites_and_preserves_product_json_and_saved_quantity(self):
        response = json.loads((_FIXTURES / "view_favorites.fr.json").read_text(encoding="utf-8"))
        first = response["favorites"][0]

        count = self.store.ingest_response("view_favorites", response, observed_at=_CAPTURED_AT)

        self.assertEqual(count, 19)
        products = self.store.list_monitored_products()
        self.assertEqual(len(products), 19)
        stored = next(product for product in products if product["product_code"] == first["code"])
        self.assertEqual(stored["name"], first["name"])
        self.assertEqual(stored["first_seen_at"], "2025-01-02T03:04:05Z")
        self.assertEqual(stored["last_seen_at"], "2025-01-02T03:04:05Z")
        self.assertEqual(stored["sources"], [{
            "source": "favorites",
            "saved_quantity": first["quantity"],
            "last_seen_at": "2025-01-02T03:04:05Z",
        }])

        history = self.store.price_history(first["code"])
        self.assertEqual(len(history), 1)
        expected_price = None if first["price"] is None else int(Decimal(str(first["price"])) * 100)
        self.assertEqual(history[0]["price_minor"], expected_price)
        self.assertEqual(history[0]["currency"], "CAD")
        self.assertEqual(history[0]["size"], first.get("size"))
        self.assertEqual(history[0]["unit_price"], first.get("unit_price"))
        self.assertIs(type(history[0]["on_sale"]), type(first.get("on_sale")))
        self.assertIs(type(history[0]["is_weighted"]), type(first.get("is_weighted")))
        self.assertEqual(history[0]["payload"], first)

        reopened = SQLiteMonitorStore(self.store.database_path)
        self.assertEqual(reopened.list_monitored_products(), products)
        self.assertEqual(reopened.price_history(first["code"]), history)

    def test_ingests_empty_purchased_products_response_without_inventing_items(self):
        response = json.loads((_FIXTURES / "view_purchased_products.page-1.fr.json").read_text(encoding="utf-8"))

        count = self.store.ingest_response("view_purchased_products", response, observed_at=_CAPTURED_AT)

        self.assertEqual(count, 0)
        self.assertEqual(self.store.list_monitored_products(), [])
        self.assertEqual(self.store.price_history("not-present"), [])

    def test_same_product_from_both_sources_has_one_identity_and_two_observations(self):
        favorites_response = json.loads((_FIXTURES / "view_favorites.fr.json").read_text(encoding="utf-8"))
        favorite = favorites_response["favorites"][0]
        purchased_product = {key: value for key, value in favorite.items() if key != "quantity"}
        purchased_response = {"language": "fr", "page": 1, "total": 1, "products": [purchased_product]}

        self.store.ingest_response("view_favorites", {**favorites_response, "favorites": [favorite]}, observed_at=_CAPTURED_AT)
        self.store.ingest_response(
            "view_purchased_products",
            purchased_response,
            observed_at=_CAPTURED_AT + timedelta(minutes=1),
        )

        products = self.store.list_monitored_products()
        self.assertEqual(len(products), 1)
        self.assertEqual(
            [(source["source"], source["saved_quantity"]) for source in products[0]["sources"]],
            [("favorites", favorite["quantity"]), ("purchased", None)],
        )
        history = self.store.price_history(favorite["code"])
        self.assertEqual([item["source"] for item in history], ["favorites", "purchased"])
        self.assertEqual([item["observed_at"] for item in history], [
            "2025-01-02T03:04:05Z",
            "2025-01-02T03:05:05Z",
        ])

    def test_invalid_product_rejects_the_whole_response_without_partial_writes(self):
        response = json.loads((_FIXTURES / "view_favorites.fr.json").read_text(encoding="utf-8"))
        malformed = dict(response["favorites"][1])
        malformed.pop("code")
        response = {**response, "favorites": [response["favorites"][0], malformed]}

        with self.assertRaisesRegex(ValueError, "product code"):
            self.store.ingest_response("view_favorites", response, observed_at=_CAPTURED_AT)

        self.assertEqual(self.store.list_monitored_products(), [])
        self.assertEqual(self.store.price_history(response["favorites"][0]["code"]), [])


if __name__ == "__main__":
    unittest.main()

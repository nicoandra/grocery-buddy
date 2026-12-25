import hashlib
import json
import threading
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from grocery.monitor_api import create_server
from grocery.storage import SQLiteMonitorStore


class MonitorQueryAPITests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "monitor.sqlite3"

    def tearDown(self):
        self.temporary_directory.cleanup()

    @contextmanager
    def _serve(self, database_path=None, *, allowed_origins=None):
        server = create_server(
            database_path or self.database_path,
            port=0,
            allowed_origins=allowed_origins,
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server, f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join(timeout=2)
            server.server_close()

    def _request(self, base_url, path, *, method="GET", headers=None, data=None):
        request = Request(base_url + path, data=data, headers=headers or {}, method=method)
        try:
            response = urlopen(request, timeout=3)
        except HTTPError as error:
            response = error
        with response:
            payload = response.read()
            return response.status, response.headers, json.loads(payload) if payload else None

    def test_products_and_ordered_history_serialize_without_raw_payload(self):
        store = SQLiteMonitorStore(self.database_path)
        first_seen = datetime(2025, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
        latest_seen = first_seen + timedelta(days=1)
        favorite = {
            "code": "001234",
            "name": "Café Granola",
            "price": "3.49",
            "regular_price": "4.49",
            "on_sale": True,
            "size": "500 g",
            "unit_price": "0.70 $ / 100 g",
            "private_payload_marker": "must-not-be-serialized",
            "quantity": 2,
        }
        purchased = {
            "code": "001234",
            "name": "Café Granola",
            "price": "2.99",
            "regular_price": "3.99",
            "on_sale": False,
            "size": "500 g",
            "unit_price": "0.60 $ / 100 g",
            "private_payload_marker": "must-not-be-serialized",
        }
        store.ingest_response(
            "view_favorites",
            {"favorites": [favorite]},
            observed_at=first_seen,
        )
        store.ingest_response(
            "view_purchased_products",
            {"products": [purchased]},
            observed_at=latest_seen,
        )

        with self._serve() as (_, base_url):
            status, _, listing = self._request(base_url, "/api/products")
            self.assertEqual(status, 200)
            self.assertEqual(listing, {"products": [{
                "product_code": "001234",
                "name": "Café Granola",
                "sources": ["favorites", "purchased"],
                "first_seen_at": "2025-01-02T03:04:05Z",
                "last_seen_at": "2025-01-03T03:04:05Z",
                "latest_price": {
                    "current_price_minor": 299,
                    "regular_price_minor": 399,
                    "currency": "CAD",
                    "on_sale": False,
                    "source": "purchased",
                    "observed_at": "2025-01-03T03:04:05Z",
                    "price_options": [],
                },
            }]})

            status, _, history = self._request(base_url, "/api/products/001234/history")
            self.assertEqual(status, 200)
            self.assertEqual(history, {"product_code": "001234", "history": [
                {
                    "current_price_minor": 349,
                    "regular_price_minor": 449,
                    "currency": "CAD",
                    "on_sale": True,
                    "source": "favorites",
                    "observed_at": "2025-01-02T03:04:05Z",
                    "price_options": [],
                },
                {
                    "current_price_minor": 299,
                    "regular_price_minor": 399,
                    "currency": "CAD",
                    "on_sale": False,
                    "source": "purchased",
                    "observed_at": "2025-01-03T03:04:05Z",
                    "price_options": [],
                },
            ]})
            serialized = json.dumps({"products": listing, "history": history}, ensure_ascii=False)
            self.assertNotIn("payload", serialized)
            self.assertNotIn("private_payload_marker", serialized)
            self.assertNotIn("unit_price", serialized)

    def test_explicit_price_options_are_projected_for_current_and_history_without_raw_payload(self):
        store = SQLiteMonitorStore(self.database_path)
        first_seen = datetime(2025, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
        latest_seen = first_seen + timedelta(days=1)
        first_option = {
            "total_price": 6.29,
            "min_quantity": 1,
            "unit_price": None,
            "unit_price_basis": None,
            "expires_at": None,
        }
        multi_buy_option = {
            "total_price": 10.58,
            "min_quantity": 2,
            "unit_price": 1.058,
            "unit_price_basis": {"quantity": 100, "unit": "g"},
            "expires_at": None,
        }
        store.ingest_response(
            "view_favorites",
            {"favorites": [{
                "code": "029145081064",
                "name": "Package-priced product",
                "price": "6.29",
                "price_options": [first_option],
            }]},
            observed_at=first_seen,
        )
        store.ingest_response(
            "view_purchased_products",
            {"products": [{
                "code": "029145081064",
                "name": "Package-priced product",
                "price": "10.58",
                "price_options": [multi_buy_option, {
                    "total_price": 10 ** 400,
                    "min_quantity": 2,
                    "unit_price": None,
                    "unit_price_basis": None,
                    "expires_at": None,
                }],
                "private_payload_marker": "must-not-be-serialized",
            }]},
            observed_at=latest_seen,
        )
        database_before_gets = self.database_path.read_bytes()

        with self._serve() as (_, base_url):
            status, _, listing = self._request(base_url, "/api/products")
            self.assertEqual(status, 200)
            latest = listing["products"][0]["latest_price"]
            self.assertEqual(latest["current_price_minor"], 1058)
            self.assertEqual(latest["price_options"], [multi_buy_option])

            status, _, history = self._request(base_url, "/api/products/029145081064/history")
            self.assertEqual(status, 200)
            self.assertEqual(
                [point["price_options"] for point in history["history"]],
                [[first_option], [multi_buy_option]],
            )
            serialized = json.dumps({"products": listing, "history": history})
            self.assertNotIn("private_payload_marker", serialized)
            self.assertNotIn("price_text", serialized)

        self.assertEqual(self.database_path.read_bytes(), database_before_gets)

    def test_explicit_legacy_offer_fields_project_package_option_without_inference(self):
        store = SQLiteMonitorStore(self.database_path)
        observed_at = datetime(2025, 4, 1, 12, 0, tzinfo=timezone.utc)
        source_product = {
            "code": "029145081064",
            "name": "Package-priced product",
            "price": "10.58",
            "price_text": "2 / 10,58 $",
            "unit_price": "ou 6,29 $ ch. 1,06 $ /100 g",
            "size": "500 g",
            "is_weighted": False,
            "private_payload_marker": "must-not-be-serialized",
        }
        ambiguous_product = {
            **source_product,
            "code": "029145081065",
            "name": "Ambiguous package-priced product",
            "price_text": "2 for 10,58 $",
            "unit_price": None,
        }
        explicitly_empty_product = {
            **source_product,
            "code": "029145081066",
            "name": "Explicitly empty normalized options",
            "price_options": [],
        }
        store.ingest_response(
            "view_favorites",
            {"favorites": [source_product, ambiguous_product, explicitly_empty_product]},
            observed_at=observed_at,
        )
        expected_options = [
            {
                "total_price": 6.29,
                "min_quantity": 1,
                "unit_price": None,
                "unit_price_basis": None,
                "expires_at": None,
            },
            {
                "total_price": 10.58,
                "min_quantity": 2,
                "unit_price": 1.06,
                "unit_price_basis": {"quantity": 100, "unit": "g"},
                "expires_at": None,
            },
        ]
        database_before_gets = self.database_path.read_bytes()

        with self._serve() as (_, base_url):
            status, _, listing = self._request(base_url, "/api/products")
            self.assertEqual(status, 200)
            products = {product["product_code"]: product for product in listing["products"]}
            self.assertEqual(products["029145081064"]["latest_price"]["price_options"], expected_options)
            self.assertEqual(products["029145081065"]["latest_price"]["price_options"], [])
            self.assertEqual(products["029145081066"]["latest_price"]["price_options"], [])

            status, _, history = self._request(base_url, "/api/products/029145081064/history")
            self.assertEqual(status, 200)
            self.assertEqual(history["history"][0]["price_options"], expected_options)
            serialized = json.dumps({"products": listing, "history": history})
            self.assertNotIn("price_text", serialized)
            self.assertNotIn("private_payload_marker", serialized)
            self.assertNotIn("5.29", serialized)

        self.assertEqual(self.database_path.read_bytes(), database_before_gets)

    def test_empty_listing_and_unknown_product_are_explicit(self):
        SQLiteMonitorStore(self.database_path)

        with self._serve() as (_, base_url):
            status, _, listing = self._request(base_url, "/api/products")
            self.assertEqual((status, listing), (200, {"products": []}))

            status, _, unknown = self._request(base_url, "/api/products/999999/history")
            self.assertEqual(status, 404)
            self.assertEqual(unknown, {"error": "product_not_found"})

    def test_malformed_paths_and_invalid_product_codes_are_rejected(self):
        SQLiteMonitorStore(self.database_path)

        with self._serve() as (_, base_url):
            for path, expected_status in (
                ("/api/products/not-a-code/history", 400),
                ("/api/products/%ZZ/history", 400),
                ("/api/products/%E0%A4/history", 400),
                ("/api/products/001234/history/extra", 404),
                ("/api/products?sql=select", 400),
            ):
                with self.subTest(path=path):
                    status, _, _ = self._request(base_url, path)
                    self.assertEqual(status, expected_status)

    def test_reserved_characters_in_database_path_are_opened_as_literal_path(self):
        database_path = Path(self.temporary_directory.name) / "monitor ? hash# data.sqlite3"
        store = SQLiteMonitorStore(database_path)
        store.ingest_response(
            "view_favorites",
            {"favorites": [{"code": "000001", "name": "Literal path", "price": "1.25"}]},
            observed_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
        )

        with self._serve(database_path) as (_, base_url):
            status, _, listing = self._request(base_url, "/api/products")

        self.assertEqual(status, 200)
        self.assertEqual(listing["products"][0]["product_code"], "000001")

    def test_missing_database_returns_service_error_without_creating_file(self):
        missing_path = Path(self.temporary_directory.name) / "missing ?# monitor.sqlite3"
        self.assertFalse(missing_path.exists())

        with self._serve(missing_path) as (_, base_url):
            status, _, body = self._request(base_url, "/api/products")

        self.assertEqual(status, 503)
        self.assertEqual(body, {"error": "database_unavailable"})
        self.assertFalse(missing_path.exists())

    def test_write_methods_are_rejected_and_database_bytes_remain_unchanged(self):
        store = SQLiteMonitorStore(self.database_path)
        store.ingest_response(
            "view_favorites",
            {"favorites": [{"code": "000001", "name": "Read-only", "price": "1.25"}]},
            observed_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
        )
        before = hashlib.sha256(self.database_path.read_bytes()).digest()

        with self._serve() as (_, base_url):
            for method in ("POST", "PUT", "PATCH", "DELETE"):
                with self.subTest(method=method):
                    status, _, _ = self._request(
                        base_url,
                        "/api/products",
                        method=method,
                        data=b"not a supported write",
                    )
                    self.assertEqual(status, 405)

            status, _, _ = self._request(base_url, "/api/products")
            self.assertEqual(status, 200)

        after = hashlib.sha256(self.database_path.read_bytes()).digest()
        self.assertEqual(after, before)

    def test_host_and_origin_must_match_loopback_allowlist(self):
        SQLiteMonitorStore(self.database_path)

        with self._serve(allowed_origins=("http://127.0.0.1:5173",)) as (server, base_url):
            status, headers, _ = self._request(
                base_url,
                "/api/products",
                headers={"Origin": "http://127.0.0.1:5173"},
            )
            self.assertEqual(status, 200)
            self.assertEqual(headers.get("Access-Control-Allow-Origin"), "http://127.0.0.1:5173")

            status, _, _ = self._request(
                base_url,
                "/api/products",
                headers={"Host": "attacker.example", "Origin": "http://127.0.0.1:5173"},
            )
            self.assertEqual(status, 403)

            status, _, _ = self._request(
                base_url,
                "/api/products",
                headers={"Origin": "https://attacker.example"},
            )
            self.assertEqual(status, 403)

            self.assertEqual(server.server_address[0], "127.0.0.1")

    def test_public_interface_is_read_only_and_rejects_hostile_requests(self):
        store = SQLiteMonitorStore(self.database_path)
        observed_at = datetime(2025, 2, 3, 4, 5, 6, tzinfo=timezone.utc)
        store.ingest_response(
            "view_favorites",
            {"favorites": [{
                "code": "314159",
                "name": "Regression Product",
                "price": "2.25",
                "regular_price": "2.75",
                "on_sale": False,
                "quantity": 1,
            }]},
            observed_at=observed_at,
        )
        database_before_gets = self.database_path.read_bytes()

        with self._serve() as (_, base_url):
            status, _, products = self._request(base_url, "/api/products")
            self.assertEqual(status, 200)
            self.assertEqual(products, {"products": [{
                "product_code": "314159",
                "name": "Regression Product",
                "sources": ["favorites"],
                "first_seen_at": "2025-02-03T04:05:06Z",
                "last_seen_at": "2025-02-03T04:05:06Z",
                "latest_price": {
                    "current_price_minor": 225,
                    "regular_price_minor": 275,
                    "currency": "CAD",
                    "on_sale": False,
                    "source": "favorites",
                    "observed_at": "2025-02-03T04:05:06Z",
                    "price_options": [],
                },
            }]})

            status, _, history = self._request(base_url, "/api/products/314159/history")
            self.assertEqual(status, 200)
            self.assertEqual(history, {"product_code": "314159", "history": [{
                "current_price_minor": 225,
                "regular_price_minor": 275,
                "currency": "CAD",
                "on_sale": False,
                "source": "favorites",
                "observed_at": "2025-02-03T04:05:06Z",
                "price_options": [],
            }]})
            self.assertEqual(self.database_path.read_bytes(), database_before_gets)

            status, _, body = self._request(
                base_url,
                "/api/products/1%27%20OR%20%271%27=%271/history",
            )
            self.assertEqual((status, body), (400, {"error": "invalid_product_code"}))

            status, _, body = self._request(base_url, "/" + "x" * 2048)
            self.assertEqual((status, body), (414, {"error": "path_too_long"}))

            status, _, body = self._request(
                base_url,
                "/api/products",
                headers={"Host": "attacker.example"},
            )
            self.assertEqual((status, body), (403, {"error": "request_origin_not_allowed"}))

            status, _, body = self._request(
                base_url,
                "/api/products",
                headers={"Origin": "https://attacker.example"},
            )
            self.assertEqual((status, body), (403, {"error": "request_origin_not_allowed"}))

            status, _, body = self._request(
                base_url,
                "/api/products",
                method="POST",
                data=b"unsupported write",
            )
            self.assertEqual((status, body), (405, {"error": "method_not_allowed"}))

    def test_query_api_never_calls_metro(self):
        SQLiteMonitorStore(self.database_path)

        with (
            patch("grocery.adapters.metro._call_tool", side_effect=AssertionError("unexpected Metro call")) as call_tool,
            patch("grocery.adapters.metro._call_tool_session", side_effect=AssertionError("unexpected Metro call")) as call_session,
            self._serve() as (_, base_url),
        ):
            status, _, _ = self._request(base_url, "/api/products")
            self.assertEqual(status, 200)

        call_tool.assert_not_called()
        call_session.assert_not_called()


if __name__ == "__main__":
    unittest.main()

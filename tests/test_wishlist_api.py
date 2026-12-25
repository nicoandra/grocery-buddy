import json
import socket
import sqlite3
import tempfile
import threading
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from grocery.models import LocalOfferInput
from grocery.storage import SQLiteMonitorStore
from grocery.wishlist_api import create_server


PRODUCT_EXPLORER_ORIGIN = "http://127.0.0.1:5173"


class WishlistAPITests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "watchlist.sqlite3"

    def tearDown(self):
        self.temporary_directory.cleanup()

    @contextmanager
    def _serve(self):
        server = create_server(self.database_path, port=0)
        self.assertEqual(server.server_address[0], "127.0.0.1")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server, f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join(timeout=2)
            server.server_close()

    def _request(self, base_url, path, *, method="GET", body=None, headers=None):
        request_headers = dict(headers or {})
        data = None
        if body is not None:
            data = (
                body
                if isinstance(body, bytes)
                else json.dumps(body, separators=(",", ":")).encode("utf-8")
            )
            request_headers.setdefault("Content-Type", "application/json")
        request = Request(
            base_url + path,
            data=data,
            headers=request_headers,
            method=method,
        )
        try:
            response = urlopen(request, timeout=3)
        except HTTPError as error:
            response = error
        with response:
            payload = response.read()
            return (
                response.status,
                response.headers,
                json.loads(payload) if payload else None,
            )

    def _raw_request(self, base_url, path, *, headers):
        parsed = urlsplit(base_url)
        request_lines = [f"GET {path} HTTP/1.1"]
        request_lines.extend(f"{name}: {value}" for name, value in headers)
        request_lines.append("Connection: close")
        payload = ("\r\n".join(request_lines) + "\r\n\r\n").encode("ascii")
        response_bytes = bytearray()
        with socket.create_connection((parsed.hostname, parsed.port), timeout=3) as connection:
            connection.settimeout(3)
            connection.sendall(payload)
            while True:
                chunk = connection.recv(4096)
                if not chunk:
                    break
                response_bytes.extend(chunk)
        response_head, _, response_body = bytes(response_bytes).partition(b"\r\n\r\n")
        response_lines = response_head.decode("iso-8859-1").split("\r\n")
        status = int(response_lines[0].split(" ", 2)[1])
        response_headers = {}
        for line in response_lines[1:]:
            name, value = line.split(":", 1)
            response_headers.setdefault(name.lower(), []).append(value.strip())
        return status, response_headers, json.loads(response_body) if response_body else None

    def test_default_server_binds_only_to_the_fixed_loopback_address(self):
        server = create_server(self.database_path)
        try:
            self.assertEqual(server.server_address, ("127.0.0.1", 8766))
        finally:
            server.server_close()

    def test_latest_rule_defaults_are_readable_after_removal_for_exact_identity(self):
        rules_by_store = {
            "metro": [{
                "method": "target_total",
                "threshold_minor": 1700,
                "currency": "CAD",
                "threshold_percent": None,
                "enabled": True,
            }],
            "duff": [{
                "method": "target_total",
                "threshold_minor": 3200,
                "currency": "CAD",
                "threshold_percent": None,
                "enabled": True,
            }],
        }
        with self._serve() as (_, base_url):
            for store, rules in rules_by_store.items():
                status, _, _ = self._request(
                    base_url,
                    "/api/wishlist",
                    method="PUT",
                    body={
                        "store": store,
                        "product_code": "000123",
                        "desired_quantity": 3,
                        "mode": "when_convenient",
                        "rules": rules,
                    },
                )
                self.assertEqual(status, 200)
                status, _, body = self._request(
                    base_url,
                    f"/api/wishlist/{store}/000123",
                    method="DELETE",
                )
                self.assertEqual((status, body), (200, {"removed": True}))

            for store, rules in rules_by_store.items():
                status, _, body = self._request(
                    base_url,
                    f"/api/wishlist/{store}/000123/rules",
                    headers={"Origin": PRODUCT_EXPLORER_ORIGIN},
                )
                self.assertEqual((status, body), (200, {"rules": rules}))

            status, _, _ = self._request(
                base_url,
                "/api/wishlist",
                method="PUT",
                body={
                    "store": "duff",
                    "product_code": "000124",
                    "desired_quantity": 1,
                    "mode": "when_convenient",
                    "rules": [],
                },
            )
            self.assertEqual(status, 200)
            status, _, body = self._request(
                base_url,
                "/api/wishlist/duff/000124",
                method="DELETE",
            )
            self.assertEqual((status, body), (200, {"removed": True}))
            status, _, body = self._request(
                base_url,
                "/api/wishlist/duff/000124/rules",
            )
            self.assertEqual((status, body), (200, {"rules": []}))

            status, headers, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/rules",
                method="OPTIONS",
                headers={
                    "Origin": PRODUCT_EXPLORER_ORIGIN,
                    "Access-Control-Request-Method": "GET",
                },
            )
            self.assertEqual((status, body), (204, None))
            self.assertIn("GET", headers.get("Access-Control-Allow-Methods", ""))

            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000124/rules",
            )
            self.assertEqual((status, body), (200, {"rules": None}))
            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/rules",
                headers={"Origin": "http://example.invalid"},
            )
            self.assertEqual((status, body), (403, {"error": "origin_not_allowed"}))

    def test_same_leading_zero_code_in_two_stores_remains_independent(self):
        with self._serve() as (_, base_url):
            for store in ("metro", "duff"):
                status, _, body = self._request(
                    base_url,
                    "/api/wishlist",
                    method="PUT",
                    body={
                        "store": store,
                        "product_code": "000123",
                        "desired_quantity": 2,
                        "mode": "add_now",
                        "rules": [],
                    },
                )
                self.assertEqual((status, body), (200, {
                    "item": {
                        "store": store,
                        "product_code": "000123",
                        "desired_quantity": 2,
                        "mode": "add_now",
                        "rules": [],
                    },
                }))

            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123",
                method="DELETE",
            )
            self.assertEqual((status, body), (200, {"removed": True}))
            status, _, body = self._request(base_url, "/api/wishlist")
            self.assertEqual((status, body), (200, {
                "items": [{
                    "store": "duff",
                    "product_code": "000123",
                    "desired_quantity": 2,
                    "mode": "add_now",
                    "rules": [],
                    "current_observation_id": None,
                    "current_offer_batch_id": None,
                    "offer_batches": [],
                    "readiness": {
                        "ready": True,
                        "matching_rules": [],
                        "new_alerts": [],
                    },
                }],
            }))

    def test_duplicate_host_and_origin_headers_are_rejected(self):
        with self._serve() as (server, base_url):
            expected_host = f"127.0.0.1:{server.server_port}"
            status, _, body = self._raw_request(
                base_url,
                "/api/wishlist",
                headers=[("Host", expected_host), ("Host", expected_host)],
            )
            self.assertEqual((status, body), (403, {"error": "invalid_host"}))

            status, headers, body = self._raw_request(
                base_url,
                "/api/wishlist",
                headers=[
                    ("Host", expected_host),
                    ("Origin", PRODUCT_EXPLORER_ORIGIN),
                    ("Origin", PRODUCT_EXPLORER_ORIGIN),
                ],
            )
            self.assertEqual((status, body), (403, {"error": "origin_not_allowed"}))
            self.assertNotIn("access-control-allow-origin", headers)

    def test_rejected_offer_values_preserve_public_wishlist_offer_alert_and_monitor_state(self):
        monitor = SQLiteMonitorStore(self.database_path)
        first_time = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        product = {
            "code": "000123",
            "name": "Apples",
            "size": "500 g",
            "is_weighted": False,
        }
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{**product, "price": "12.00"}]},
            observed_at=first_time,
        )
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{**product, "price": "11.00"}]},
            observed_at=first_time + timedelta(days=1),
        )
        first_observation, second_observation = monitor.price_history("000123")
        monitor_products_before = monitor.list_monitored_products()
        monitor_history_before = monitor.price_history("000123")

        with self._serve() as (_, base_url):
            for store, mode, rules in (
                ("metro", "when_convenient", [{
                    "method": "target_total",
                    "threshold_minor": 900,
                    "currency": "CAD",
                    "threshold_percent": None,
                    "enabled": True,
                }]),
                ("duff", "add_now", []),
            ):
                status, _, body = self._request(
                    base_url,
                    "/api/wishlist",
                    method="PUT",
                    body={
                        "store": store,
                        "product_code": "000123",
                        "desired_quantity": 2,
                        "mode": mode,
                        "rules": rules,
                    },
                )
                self.assertEqual(status, 200)
                self.assertEqual(body["item"]["store"], store)

            first_offer = {
                "minimum_quantity": 3,
                "offer_total_quantity": 3,
                "offer_total_minor": 900,
                "single_unit_baseline_minor": 400,
                "currency": "CAD",
            }
            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/offers",
                method="POST",
                body={"observation_id": first_observation["id"], "offers": [first_offer]},
            )
            self.assertEqual((status, body), (201, {
                "batch": {"batch_id": 1, "observation_id": first_observation["id"]},
            }))

            status, _, before_items = self._request(base_url, "/api/wishlist")
            self.assertEqual(status, 200)
            status, _, before_alerts = self._request(base_url, "/api/wishlist/alerts")
            self.assertEqual((status, before_alerts), (200, {"alerts": []}))

            rejected_requests = (
                (
                    "/api/wishlist/duff/000123/offers",
                    {"observation_id": first_observation["id"], "offers": [first_offer]},
                    {"error": "invalid_observation"},
                ),
                (
                    "/api/wishlist/metro/000123/offers",
                    {"observation_id": second_observation["id"], "offers": [{
                        **first_offer,
                        "minimum_quantity": 0,
                    }]},
                    {"error": "invalid_request"},
                ),
                (
                    "/api/wishlist/metro/000123/offers",
                    {"observation_id": second_observation["id"], "offers": [{
                        **first_offer,
                        "currency": "cad",
                    }]},
                    {"error": "invalid_request"},
                ),
            )
            for path, body, expected_error in rejected_requests:
                status, _, response_body = self._request(
                    base_url,
                    path,
                    method="POST",
                    body=body,
                )
                self.assertEqual((status, response_body), (400, expected_error))
                status, _, after_items = self._request(base_url, "/api/wishlist")
                self.assertEqual((status, after_items), (200, before_items))
                status, _, after_alerts = self._request(base_url, "/api/wishlist/alerts")
                self.assertEqual((status, after_alerts), (200, before_alerts))
                self.assertEqual(monitor.list_monitored_products(), monitor_products_before)
                self.assertEqual(monitor.price_history("000123"), monitor_history_before)

            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/offers",
                method="POST",
                body={
                    "observation_id": second_observation["id"],
                    "offers": [first_offer],
                },
            )
            self.assertEqual((status, body), (201, {
                "batch": {
                    "batch_id": 2,
                    "observation_id": second_observation["id"],
                },
            }))

    def test_explicit_upsert_and_listing_preserve_leading_zero_product_code(self):
        with self._serve() as (_, base_url):
            status, _, body = self._request(base_url, "/api/wishlist")
            self.assertEqual((status, body), (200, {"items": []}))

            status, _, body = self._request(
                base_url,
                "/api/wishlist",
                method="PUT",
                body={
                    "store": "metro",
                    "product_code": "000123",
                    "desired_quantity": 2,
                    "mode": "add_now",
                    "rules": [],
                },
                headers={"Origin": PRODUCT_EXPLORER_ORIGIN},
            )
            self.assertEqual((status, body), (200, {
                "item": {
                    "store": "metro",
                    "product_code": "000123",
                    "desired_quantity": 2,
                    "mode": "add_now",
                    "rules": [],
                },
            }))

            status, _, body = self._request(base_url, "/api/wishlist")
            self.assertEqual(status, 200)
            self.assertEqual(body["items"][0]["product_code"], "000123")
            self.assertEqual(body["items"][0]["readiness"]["ready"], True)

    def test_explicit_update_and_remove_use_the_exact_store_product_identity(self):
        with self._serve() as (_, base_url):
            for product_code in ("000123", "123", "gid://shopify/Product/000123"):
                status, _, body = self._request(
                    base_url,
                    "/api/wishlist",
                    method="PUT",
                    body={
                        "store": "metro",
                        "product_code": product_code,
                        "desired_quantity": 2,
                        "mode": "add_now",
                        "rules": [],
                    },
                )
                self.assertEqual(status, 200)
                self.assertEqual(body["item"]["product_code"], product_code)

            status, _, body = self._request(
                base_url,
                "/api/wishlist",
                method="PUT",
                body={
                    "store": "metro",
                    "product_code": "000123",
                    "desired_quantity": 5,
                    "mode": "when_convenient",
                    "rules": [],
                },
            )
            self.assertEqual((status, body), (200, {
                "item": {
                    "store": "metro",
                    "product_code": "000123",
                    "desired_quantity": 5,
                    "mode": "when_convenient",
                    "rules": [],
                },
            }))

            encoded_gid = quote("gid://shopify/Product/000123", safe="")
            status, _, body = self._request(
                base_url,
                f"/api/wishlist/metro/{encoded_gid}",
                method="DELETE",
                headers={"Origin": PRODUCT_EXPLORER_ORIGIN},
            )
            self.assertEqual((status, body), (200, {"removed": True}))

            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123",
                method="DELETE",
                headers={"Origin": PRODUCT_EXPLORER_ORIGIN},
            )
            self.assertEqual((status, body), (200, {"removed": True}))

            status, _, body = self._request(base_url, "/api/wishlist")
            self.assertEqual(status, 200)
            self.assertEqual(
                [(item["store"], item["product_code"]) for item in body["items"]],
                [("metro", "123")],
            )
            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123",
                method="DELETE",
            )
            self.assertEqual((status, body), (404, {"error": "wishlist_item_not_found"}))

    def test_offer_history_uses_exact_observation_and_current_fetch_for_readiness(self):
        monitor = SQLiteMonitorStore(self.database_path)
        first_time = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        product = {
            "code": "000123",
            "name": "Apples",
            "size": "500 g",
            "is_weighted": False,
        }
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{**product, "price": "12.00"}]},
            observed_at=first_time,
        )
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{**product, "price": "11.00"}]},
            observed_at=first_time + timedelta(days=1),
        )
        first_observation, second_observation = monitor.price_history("000123")

        with self._serve() as (_, base_url):
            status, _, body = self._request(
                base_url,
                "/api/wishlist",
                method="PUT",
                body={
                    "store": "metro",
                    "product_code": "000123",
                    "desired_quantity": 2,
                    "mode": "when_convenient",
                    "rules": [{
                        "method": "target_total",
                        "threshold_minor": 900,
                        "currency": "CAD",
                        "threshold_percent": None,
                        "enabled": True,
                    }],
                },
            )
            self.assertEqual(status, 200)
            self.assertEqual(body["item"]["product_code"], "000123")

            first_offer = {
                "minimum_quantity": 3,
                "offer_total_quantity": 3,
                "offer_total_minor": 900,
                "single_unit_baseline_minor": 400,
                "currency": "CAD",
            }
            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/offers",
                method="POST",
                body={"observation_id": first_observation["id"], "offers": [first_offer]},
                headers={"Origin": PRODUCT_EXPLORER_ORIGIN},
            )
            self.assertEqual((status, body), (201, {
                "batch": {
                    "batch_id": 1,
                    "observation_id": first_observation["id"],
                },
            }))

            status, _, body = self._request(base_url, "/api/wishlist")
            self.assertEqual(status, 200)
            item = body["items"][0]
            self.assertEqual(item["product_code"], "000123")
            self.assertEqual(item["current_observation_id"], second_observation["id"])
            self.assertIsNone(item["current_offer_batch_id"])
            self.assertEqual(item["offer_batches"][0]["observation_id"], first_observation["id"])
            self.assertFalse(item["offer_batches"][0]["is_current"])
            self.assertFalse(item["readiness"]["ready"])
            self.assertEqual(item["readiness"]["matching_rules"], [])

            second_offer = {**first_offer, "offer_total_minor": 850}
            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/offers",
                method="POST",
                body={"observation_id": second_observation["id"], "offers": [second_offer]},
                headers={"Origin": PRODUCT_EXPLORER_ORIGIN},
            )
            self.assertEqual((status, body), (201, {
                "batch": {
                    "batch_id": 2,
                    "observation_id": second_observation["id"],
                },
            }))

            status, _, body = self._request(base_url, "/api/wishlist")
            self.assertEqual(status, 200)
            item = body["items"][0]
            self.assertEqual(item["current_offer_batch_id"], 2)
            self.assertEqual(
                [batch["is_current"] for batch in item["offer_batches"]],
                [False, True],
            )
            self.assertTrue(item["readiness"]["ready"])
            self.assertEqual(
                [match["observation_id"] for match in item["readiness"]["matching_rules"]],
                [second_observation["id"]],
            )

            status, _, body = self._request(base_url, "/api/wishlist/alerts")
            expected_rule = {
                "method": "target_total",
                "threshold_minor": 900,
                "currency": "CAD",
                "threshold_percent": None,
                "enabled": True,
            }
            expected_details = {
                "method": "target_total",
                "threshold_minor": 900,
                "threshold_percent": None,
                "currency": "CAD",
                "batch_id": 2,
                "observation_id": second_observation["id"],
                "monitor_price_minor": 1100,
                "monitor_currency": "CAD",
                "offers": [{
                    "position": 0,
                    "minimum_quantity": 3,
                    "intended_quantity": 3,
                    "offer_total_quantity": 3,
                    "offer_total_minor": 850,
                    "single_unit_baseline_minor": 400,
                    "baseline_total_minor": 1200,
                    "saving_minor": 350,
                    "currency": "CAD",
                }],
                "intended_quantity": 3,
                "baseline_total_minor": 1200,
                "offer_total_minor": 850,
                "saving_minor": 350,
            }
            self.assertEqual((status, body), (200, {
                "alerts": [{
                    "alert_id": 1,
                    "store": "metro",
                    "product_code": "000123",
                    "rule": expected_rule,
                    "rule_key": (
                        '{"position":0,"rule":{"currency":"CAD","enabled":true,'
                        '"method":"target_total","threshold_minor":900,"threshold_percent":null}}'
                    ),
                    "observation_id": second_observation["id"],
                    "observed_at": "2025-04-02T12:00:00Z",
                    "details": expected_details,
                }],
            }))
            first_alert_listing = body
            status, _, repeated_alerts = self._request(base_url, "/api/wishlist/alerts")
            self.assertEqual((status, repeated_alerts), (200, first_alert_listing))

    def test_host_origin_method_path_and_preflight_are_exactly_restricted(self):
        with self._serve() as (server, base_url):
            status, _, body = self._request(
                base_url,
                "/api/wishlist",
                headers={"Host": f"localhost:{server.server_port}"},
            )
            self.assertEqual((status, body), (403, {"error": "invalid_host"}))

            status, headers, body = self._request(
                base_url,
                "/api/wishlist",
                headers={"Origin": "http://127.0.0.1:5173/"},
            )
            self.assertEqual((status, body), (403, {"error": "origin_not_allowed"}))
            self.assertIsNone(headers.get("Access-Control-Allow-Origin"))

            status, headers, body = self._request(
                base_url,
                "/api/wishlist",
                method="PATCH",
                headers={"Origin": PRODUCT_EXPLORER_ORIGIN},
            )
            self.assertEqual((status, body), (405, {"error": "method_not_allowed"}))
            self.assertEqual(headers.get("Allow"), "GET, PUT, OPTIONS")
            self.assertEqual(headers.get("Access-Control-Allow-Origin"), PRODUCT_EXPLORER_ORIGIN)

            status, _, body = self._request(base_url, "/api/wishlist?unexpected=1")
            self.assertEqual((status, body), (400, {"error": "invalid_path"}))
            status, _, body = self._request(base_url, "/api/unknown")
            self.assertEqual((status, body), (404, {"error": "not_found"}))
            status, _, body = self._request(base_url, "/api/cart")
            self.assertEqual((status, body), (404, {"error": "not_found"}))

            status, headers, body = self._request(
                base_url,
                "/api/wishlist",
                method="OPTIONS",
                headers={
                    "Origin": PRODUCT_EXPLORER_ORIGIN,
                    "Access-Control-Request-Method": "PUT",
                    "Access-Control-Request-Headers": "content-type",
                },
            )
            self.assertEqual((status, body), (204, None))
            self.assertEqual(headers.get("Access-Control-Allow-Origin"), PRODUCT_EXPLORER_ORIGIN)
            self.assertEqual(headers.get("Access-Control-Allow-Methods"), "GET, PUT")
            self.assertEqual(headers.get("Access-Control-Allow-Headers"), "Content-Type")
            self.assertEqual(headers.get("Access-Control-Max-Age"), "600")
            self.assertEqual(headers.get("Vary"), "Origin")

            status, _, body = self._request(
                base_url,
                "/api/wishlist",
                method="OPTIONS",
                headers={
                    "Origin": PRODUCT_EXPLORER_ORIGIN,
                    "Access-Control-Request-Method": "PATCH",
                },
            )
            self.assertEqual((status, body), (403, {"error": "preflight_not_allowed"}))

    def test_rejected_writes_preserve_wishlist_offers_alerts_and_monitor_data(self):
        monitor = SQLiteMonitorStore(self.database_path)
        observed_at = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{
                "code": "000123",
                "name": "Apples",
                "price": "12.00",
                "size": "500 g",
                "is_weighted": False,
            }]},
            observed_at=observed_at,
        )
        observation = monitor.price_history("000123")[0]
        monitored_products_before = monitor.list_monitored_products()
        price_history_before = monitor.price_history("000123")

        item_request = {
            "store": "metro",
            "product_code": "000123",
            "desired_quantity": 2,
            "mode": "when_convenient",
            "rules": [{
                "method": "target_total",
                "threshold_minor": 900,
                "currency": "CAD",
                "threshold_percent": None,
                "enabled": True,
            }],
        }
        with self._serve() as (_, base_url):
            status, _, body = self._request(
                base_url, "/api/wishlist", method="PUT", body=item_request
            )
            self.assertEqual(status, 200)
            self.assertEqual(body["item"]["product_code"], "000123")

            status, _, before_items = self._request(base_url, "/api/wishlist")
            self.assertEqual(status, 200)
            status, _, before_alerts = self._request(base_url, "/api/wishlist/alerts")
            self.assertEqual((status, before_alerts), (200, {"alerts": []}))

            invalid_item = {**item_request, "desired_quantity": True}
            status, _, body = self._request(
                base_url, "/api/wishlist", method="PUT", body=invalid_item
            )
            self.assertEqual((status, body), (400, {"error": "invalid_request"}))

            status, _, body = self._request(
                base_url,
                "/api/wishlist",
                method="PUT",
                body=item_request,
                headers={"Content-Type": "text/plain"},
            )
            self.assertEqual((status, body), (415, {"error": "unsupported_media_type"}))

            status, _, body = self._request(
                base_url,
                "/api/wishlist",
                method="PUT",
                body=b'{"store":"metro","store":"duff"}',
            )
            self.assertEqual((status, body), (400, {"error": "invalid_json"}))

            deeply_nested = b'{"value":' + b"[" * 2000 + b"0" + b"]" * 2000 + b"}"
            status, _, body = self._request(
                base_url,
                "/api/wishlist",
                method="PUT",
                body=deeply_nested,
            )
            self.assertEqual((status, body), (400, {"error": "invalid_request"}))

            status, _, body = self._request(
                base_url,
                "/api/wishlist",
                method="PUT",
                body={"padding": "x" * (64 * 1024)},
            )
            self.assertEqual((status, body), (413, {"error": "request_body_too_large"}))

            invalid_offer = {
                "minimum_quantity": 3,
                "offer_total_quantity": 3,
                "offer_total_minor": 900,
                "single_unit_baseline_minor": 400,
                "currency": "CAD",
            }
            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/offers",
                method="POST",
                body={"observation_id": observation["id"] + 99, "offers": [invalid_offer]},
            )
            self.assertEqual((status, body), (400, {"error": "invalid_observation"}))

            invalid_offer = {**invalid_offer, "offer_total_quantity": 4}
            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/offers",
                method="POST",
                body={"observation_id": observation["id"], "offers": [invalid_offer]},
            )
            self.assertEqual((status, body), (400, {"error": "invalid_request"}))

            status, _, after_items = self._request(base_url, "/api/wishlist")
            self.assertEqual((status, after_items), (200, before_items))
            status, _, after_alerts = self._request(base_url, "/api/wishlist/alerts")
            self.assertEqual((status, after_alerts), (200, before_alerts))
            self.assertEqual(monitor.list_monitored_products(), monitored_products_before)
            self.assertEqual(monitor.price_history("000123"), price_history_before)

    def test_conditional_move_uses_current_readiness_and_offer_quantity_only(self):
        monitor = SQLiteMonitorStore(self.database_path)
        observed_at = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [
                {"code": "000123", "name": "Apples", "price": "12.00"},
                {"code": "000456", "name": "Pears", "price": "8.00"},
            ]},
            observed_at=observed_at,
        )
        observations = {
            item["product_code"]: item
            for product_code in ("000123", "000456")
            for item in monitor.price_history(product_code)
        }
        monitor_state_before = monitor.list_monitored_products()
        history_before = {
            code: monitor.price_history(code) for code in ("000123", "000456")
        }
        rule = {
            "method": "target_total",
            "threshold_minor": 900,
            "currency": "CAD",
            "threshold_percent": None,
            "enabled": True,
        }

        with self._serve() as (_, base_url):
            for product_code in ("000123", "000456"):
                status, _, _ = self._request(
                    base_url,
                    "/api/wishlist",
                    method="PUT",
                    body={
                        "store": "metro",
                        "product_code": product_code,
                        "desired_quantity": 2,
                        "mode": "when_convenient",
                        "rules": [rule],
                    },
                )
                self.assertEqual(status, 200)

            offer = {
                "minimum_quantity": 3,
                "offer_total_quantity": 3,
                "offer_total_minor": 900,
                "single_unit_baseline_minor": 400,
                "currency": "CAD",
            }
            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/offers",
                method="POST",
                body={"observation_id": observations["000123"]["id"], "offers": [offer]},
            )
            self.assertEqual(status, 201)

            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/simulated-cart",
                method="POST",
            )
            expected_item = {
                "store": "metro",
                "product_code": "000123",
                "desired_quantity": 2,
                "effective_quantity": 3,
            }
            self.assertEqual((status, body), (200, {"item": expected_item}))

            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000456/simulated-cart",
                method="POST",
                body={"ready": True, "effective_quantity": 3},
            )
            self.assertEqual((status, body), (400, {"error": "invalid_request"}))
            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000456/simulated-cart",
                method="POST",
            )
            self.assertEqual((status, body), (409, {"error": "wishlist_item_not_ready"}))
            status, _, body = self._request(base_url, "/api/simulated-cart")
            self.assertEqual((status, body), (200, {"items": [expected_item]}))
            status, _, body = self._request(base_url, "/api/wishlist")
            self.assertEqual((status, body["items"][0]["product_code"]), (200, "000456"))
            self.assertFalse(body["items"][0]["readiness"]["ready"])
            self.assertEqual(monitor.list_monitored_products(), monitor_state_before)
            self.assertEqual(
                {code: monitor.price_history(code) for code in history_before},
                history_before,
            )

    def test_observation_change_before_cart_transaction_conflicts_without_moving_item(self):
        monitor = SQLiteMonitorStore(self.database_path)
        observed_at = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{"code": "000123", "name": "Apples", "price": "12.00"}]},
            observed_at=observed_at,
        )
        observation = monitor.price_history("000123")[0]

        with self._serve() as (server, base_url):
            status, _, _ = self._request(
                base_url,
                "/api/wishlist",
                method="PUT",
                body={
                    "store": "metro",
                    "product_code": "000123",
                    "desired_quantity": 2,
                    "mode": "when_convenient",
                    "rules": [{
                        "method": "target_total",
                        "threshold_minor": 900,
                        "currency": "CAD",
                        "threshold_percent": None,
                        "enabled": True,
                    }],
                },
            )
            self.assertEqual(status, 200)
            status, _, _ = self._request(
                base_url,
                "/api/wishlist/metro/000123/offers",
                method="POST",
                body={
                    "observation_id": observation["id"],
                    "offers": [{
                        "minimum_quantity": 3,
                        "offer_total_quantity": 3,
                        "offer_total_minor": 900,
                        "single_unit_baseline_minor": 400,
                        "currency": "CAD",
                    }],
                },
            )
            self.assertEqual(status, 201)
            wishlist_before = server.wishlist_store.get_item("metro", "000123")
            original_move = server.simulated_cart_store.move_item

            def change_observation_before_move(item, *, effective_quantity, **kwargs):
                monitor.ingest_response(
                    "view_favorites",
                    {"favorites": [{"code": "000123", "name": "Apples", "price": "11.00"}]},
                    observed_at=observed_at + timedelta(days=1),
                )
                return original_move(
                    item, effective_quantity=effective_quantity, **kwargs
                )

            server.simulated_cart_store.move_item = change_observation_before_move
            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/simulated-cart",
                method="POST",
            )

            self.assertEqual((status, body), (409, {"error": "readiness_changed"}))
            self.assertEqual(server.simulated_cart_store.list_items(), [])
            self.assertEqual(server.wishlist_store.get_item("metro", "000123"), wishlist_before)
            self.assertGreater(monitor.price_history("000123")[-1]["id"], observation["id"])

    def test_offer_batch_change_before_cart_transaction_conflicts_without_moving_item(self):
        monitor = SQLiteMonitorStore(self.database_path)
        first_time = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        product = {
            "code": "000123",
            "name": "Apples",
            "size": "500 g",
            "is_weighted": False,
        }
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{**product, "price": "15.00"}]},
            observed_at=first_time,
        )
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{**product, "price": "12.00"}]},
            observed_at=first_time + timedelta(days=1),
        )
        current_observation = monitor.price_history("000123")[-1]

        with self._serve() as (server, base_url):
            status, _, _ = self._request(
                base_url,
                "/api/wishlist",
                method="PUT",
                body={
                    "store": "metro",
                    "product_code": "000123",
                    "desired_quantity": 2,
                    "mode": "when_convenient",
                    "rules": [
                        {
                            "method": "history_drop",
                            "threshold_minor": 200,
                            "currency": "CAD",
                            "threshold_percent": None,
                            "enabled": True,
                        },
                        {
                            "method": "target_total",
                            "threshold_minor": 1000,
                            "currency": "CAD",
                            "threshold_percent": None,
                            "enabled": True,
                        },
                    ],
                },
            )
            self.assertEqual(status, 200)
            self.assertEqual(server.wishlist_store.list_offer_batches("metro", "000123"), [])
            wishlist_before = server.wishlist_store.get_item("metro", "000123")
            original_move = server.simulated_cart_store.move_item

            def add_current_batch_before_move(item, *, effective_quantity, **kwargs):
                server.wishlist_store.save_offer_batch(
                    "metro",
                    "000123",
                    current_observation["id"],
                    [LocalOfferInput(
                        minimum_quantity=3,
                        offer_total_quantity=3,
                        offer_total_minor=900,
                        single_unit_baseline_minor=400,
                        currency="CAD",
                    )],
                )
                return original_move(
                    item, effective_quantity=effective_quantity, **kwargs
                )

            server.simulated_cart_store.move_item = add_current_batch_before_move
            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/simulated-cart",
                method="POST",
            )

            self.assertEqual((status, body), (409, {"error": "readiness_changed"}))
            self.assertEqual(server.simulated_cart_store.list_items(), [])
            self.assertEqual(server.wishlist_store.get_item("metro", "000123"), wishlist_before)
            self.assertEqual(
                len(server.wishlist_store.list_offer_batches("metro", "000123")), 1
            )

    def test_readded_wishlist_item_does_not_overwrite_existing_cart_record(self):
        with self._serve() as (server, base_url):
            def save_add_now(desired_quantity):
                return self._request(
                    base_url,
                    "/api/wishlist",
                    method="PUT",
                    body={
                        "store": "metro",
                        "product_code": "000123",
                        "desired_quantity": desired_quantity,
                        "mode": "add_now",
                        "rules": [],
                    },
                )

            status, _, _ = save_add_now(2)
            self.assertEqual(status, 200)
            path = "/api/wishlist/metro/000123/simulated-cart"
            status, _, first_move = self._request(base_url, path, method="POST")
            self.assertEqual(status, 200)
            original_cart_item = first_move["item"]

            status, _, _ = save_add_now(3)
            self.assertEqual(status, 200)
            active_item = server.wishlist_store.get_item("metro", "000123")
            status, _, body = self._request(base_url, path, method="POST")

            self.assertEqual((status, body), (409, {
                "error": "simulated_cart_item_exists",
            }))
            self.assertEqual(server.simulated_cart_store.list_items()[0].to_dict(), original_cart_item)
            self.assertEqual(server.wishlist_store.get_item("metro", "000123"), active_item)
            self.assertEqual(active_item.desired_quantity, 3)

    def test_equal_matching_offer_quantities_do_not_require_a_choice(self):
        monitor = SQLiteMonitorStore(self.database_path)
        observed_at = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{"code": "000123", "name": "Apples", "price": "12.00"}]},
            observed_at=observed_at,
        )
        observation = monitor.price_history("000123")[0]

        with self._serve() as (_, base_url):
            status, _, _ = self._request(
                base_url,
                "/api/wishlist",
                method="PUT",
                body={
                    "store": "metro",
                    "product_code": "000123",
                    "desired_quantity": 2,
                    "mode": "when_convenient",
                    "rules": [{
                        "method": "target_total",
                        "threshold_minor": 1000,
                        "currency": "CAD",
                        "threshold_percent": None,
                        "enabled": True,
                    }],
                },
            )
            self.assertEqual(status, 200)
            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/offers",
                method="POST",
                body={
                    "observation_id": observation["id"],
                    "offers": [
                        {
                            "minimum_quantity": 1,
                            "offer_total_quantity": 2,
                            "offer_total_minor": 900,
                            "single_unit_baseline_minor": 400,
                            "currency": "CAD",
                        },
                        {
                            "minimum_quantity": 2,
                            "offer_total_quantity": 2,
                            "offer_total_minor": 950,
                            "single_unit_baseline_minor": 400,
                            "currency": "CAD",
                        },
                    ],
                },
            )
            self.assertEqual(status, 201)

            expected_item = {
                "store": "metro",
                "product_code": "000123",
                "desired_quantity": 2,
                "effective_quantity": 2,
            }
            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/simulated-cart",
                method="POST",
            )
            self.assertEqual((status, body), (200, {"item": expected_item}))

    def test_ambiguous_offer_quantities_require_a_valid_choice_without_early_mutation(self):
        monitor = SQLiteMonitorStore(self.database_path)
        observed_at = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{"code": "000123", "name": "Apples", "price": "12.00"}]},
            observed_at=observed_at,
        )
        observation = monitor.price_history("000123")[0]
        rule = {
            "method": "target_total",
            "threshold_minor": 1000,
            "currency": "CAD",
            "threshold_percent": None,
            "enabled": True,
        }

        with self._serve() as (server, base_url):
            status, _, _ = self._request(
                base_url,
                "/api/wishlist",
                method="PUT",
                body={
                    "store": "metro",
                    "product_code": "000123",
                    "desired_quantity": 2,
                    "mode": "when_convenient",
                    "rules": [rule],
                },
            )
            self.assertEqual(status, 200)
            offers = [
                {
                    "minimum_quantity": 3,
                    "offer_total_quantity": 3,
                    "offer_total_minor": 900,
                    "single_unit_baseline_minor": 400,
                    "currency": "CAD",
                },
                {
                    "minimum_quantity": 6,
                    "offer_total_quantity": 6,
                    "offer_total_minor": 1000,
                    "single_unit_baseline_minor": 400,
                    "currency": "CAD",
                },
            ]
            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/offers",
                method="POST",
                body={"observation_id": observation["id"], "offers": offers},
            )
            self.assertEqual(status, 201)

            path = "/api/wishlist/metro/000123/simulated-cart"
            status, _, body = self._request(base_url, path, method="POST")
            self.assertEqual((status, body), (409, {
                "error": "quantity_choice_required",
                "eligible_quantities": [3, 6],
            }))
            self.assertEqual(server.wishlist_store.get_item("metro", "000123").desired_quantity, 2)
            self.assertEqual(server.wishlist_store.list_ready_alerts("metro", "000123"), [])
            self.assertEqual(server.simulated_cart_store.list_items(), [])

            status, _, body = self._request(
                base_url, path, method="POST", body={"effective_quantity": 4}
            )
            self.assertEqual((status, body), (400, {"error": "invalid_quantity_choice"}))
            self.assertEqual(server.simulated_cart_store.list_items(), [])
            self.assertEqual(server.wishlist_store.get_item("metro", "000123").desired_quantity, 2)

            expected_item = {
                "store": "metro",
                "product_code": "000123",
                "desired_quantity": 2,
                "effective_quantity": 6,
            }
            status, _, body = self._request(
                base_url, path, method="POST", body={"effective_quantity": 6}
            )
            self.assertEqual((status, body), (200, {"item": expected_item}))
            status, _, repeated = self._request(
                base_url, path, method="POST", body={"effective_quantity": 6}
            )
            self.assertEqual((status, repeated), (200, {"item": expected_item}))
            status, _, cart_body = self._request(base_url, "/api/simulated-cart")
            self.assertEqual((status, cart_body), (200, {"items": [expected_item]}))
            self.assertIsNone(server.wishlist_store.get_item("metro", "000123"))

    def test_failed_simulated_cart_write_keeps_the_ready_wishlist_item(self):
        with self._serve() as (server, base_url):
            status, _, _ = self._request(
                base_url,
                "/api/wishlist",
                method="PUT",
                body={
                    "store": "metro",
                    "product_code": "000123",
                    "desired_quantity": 2,
                    "mode": "add_now",
                    "rules": [],
                },
            )
            self.assertEqual(status, 200)
            connection = sqlite3.connect(self.database_path)
            try:
                connection.execute(
                    """CREATE TRIGGER reject_simulated_cart_insert
                       BEFORE INSERT ON simulated_cart_item
                       BEGIN SELECT RAISE(ABORT, 'simulated cart write rejected'); END"""
                )
            finally:
                connection.close()

            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/simulated-cart",
                method="POST",
            )

            self.assertEqual((status, body), (503, {"error": "database_unavailable"}))
            self.assertEqual(server.wishlist_store.get_item("metro", "000123").desired_quantity, 2)
            self.assertEqual(server.simulated_cart_store.list_items(), [])

    def test_add_now_move_is_persistent_idempotent_and_isolated_by_store(self):
        with self._serve() as (_, base_url):
            for store, desired_quantity in (("metro", 2), ("duff", 4)):
                status, _, body = self._request(
                    base_url,
                    "/api/wishlist",
                    method="PUT",
                    body={
                        "store": store,
                        "product_code": "000123",
                        "desired_quantity": desired_quantity,
                        "mode": "add_now",
                        "rules": [],
                    },
                )
                self.assertEqual(status, 200)
                self.assertEqual(body["item"]["product_code"], "000123")

            expected_cart_item = {
                "store": "metro",
                "product_code": "000123",
                "desired_quantity": 2,
                "effective_quantity": 2,
            }
            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/simulated-cart",
                method="POST",
            )
            self.assertEqual((status, body), (200, {"item": expected_cart_item}))
            status, _, body = self._request(base_url, "/api/simulated-cart")
            self.assertEqual((status, body), (200, {"items": [expected_cart_item]}))

            status, _, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/simulated-cart",
                method="POST",
            )
            self.assertEqual((status, body), (200, {"item": expected_cart_item}))
            status, _, body = self._request(base_url, "/api/simulated-cart")
            self.assertEqual((status, body), (200, {"items": [expected_cart_item]}))
            status, headers, body = self._request(
                base_url,
                "/api/wishlist/metro/000123/simulated-cart",
                method="OPTIONS",
                headers={
                    "Origin": PRODUCT_EXPLORER_ORIGIN,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type",
                },
            )
            self.assertEqual((status, body), (204, None))
            self.assertEqual(headers.get("Access-Control-Allow-Methods"), "POST")
            status, _, body = self._request(base_url, "/api/wishlist")
            self.assertEqual(
                [(item["store"], item["product_code"], item["desired_quantity"])
                 for item in body["items"]],
                [("duff", "000123", 4)],
            )


if __name__ == "__main__":
    unittest.main()

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from grocery.adapters.base import UnsupportedOperation
from grocery.adapters.metro import MetroAdapter
from grocery.monitor_refresh import main, refresh_monitor
from grocery.storage import SQLiteMonitorStore


def _product(code, price):
    return {
        "code": code,
        "name": f"Product {code}",
        "price": price,
        "regular_price": None,
        "on_sale": False,
        "is_weighted": False,
    }


class _FakeMetroAdapter:
    def __init__(self, favorites, purchased_response=None, total=0, pages=1, error=None):
        self.favorites = favorites
        self.purchased_response = purchased_response
        self.total = total
        self.pages = pages
        self.error = error
        self.calls = []

    def view_monitor_snapshot(self):
        self.calls.append(("view_monitor_snapshot", None))
        if self.error is not None:
            raise self.error
        return self.favorites, self.purchased_response, self.total, self.pages


class MetroMonitorRefreshTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "monitor.sqlite3"
        self.observed_at = datetime(2026, 12, 22, 3, 53, 26, tzinfo=timezone.utc)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_refresh_stores_favorites_and_all_purchased_pages_at_one_timestamp(self):
        adapter = _FakeMetroAdapter(
            {"favorites": [{**_product("0001", "2.99"), "quantity": 2}], "note": "Favorites may be stale."},
            {"language": "fr", "page": 1, "total": 2, "products": [
                _product("0002", "3.50"), _product("0003", "4.25"),
            ]},
            total=2,
            pages=2,
        )

        result = refresh_monitor(self.database_path, adapter=adapter, observed_at=self.observed_at)

        self.assertEqual(adapter.calls, [("view_monitor_snapshot", None)])
        self.assertEqual(result["favorites"]["products_observed"], 1)
        self.assertEqual(result["favorites"]["freshness_note"], "Favorites may be stale.")
        self.assertEqual(result["purchased"], {"products_observed": 2, "total_products": 2, "pages_fetched": 2})
        self.assertEqual(result["observed_at"], "2026-12-22T03:53:26Z")
        self.assertEqual(SQLiteMonitorStore(self.database_path).price_history("0003")[0]["price_minor"], 425)
        self.assertEqual(SQLiteMonitorStore(self.database_path).price_history("0003")[0]["observed_at"], result["observed_at"])

    def test_zero_purchased_total_is_a_complete_first_page(self):
        adapter = _FakeMetroAdapter(
            {"favorites": [], "note": "Favorites may be stale."},
            {"language": "fr", "page": 1, "total": 0, "products": []},
            total=0,
            pages=1,
        )

        result = refresh_monitor(self.database_path, adapter=adapter, observed_at=self.observed_at)

        self.assertEqual(adapter.calls, [("view_monitor_snapshot", None)])
        self.assertEqual(result["purchased"], {"products_observed": 0, "total_products": 0, "pages_fetched": 1})

    def test_incomplete_purchase_pagination_fails_before_persisting_any_source(self):
        adapter = _FakeMetroAdapter(
            {"favorites": [{**_product("0001", "2.99"), "quantity": 1}], "note": "Favorites may be stale."},
            error=UnsupportedOperation("Metro purchased-products pagination is incomplete"),
        )

        with self.assertRaisesRegex(UnsupportedOperation, "incomplete"):
            refresh_monitor(self.database_path, adapter=adapter, observed_at=self.observed_at)

        self.assertEqual(SQLiteMonitorStore(self.database_path).list_monitored_products(), [])

    def test_invalid_purchased_product_does_not_persist_favorites(self):
        adapter = _FakeMetroAdapter(
            {"favorites": [{**_product("0001", "2.99"), "quantity": 1}], "note": None},
            {"language": "fr", "page": 1, "total": 1, "products": [{"code": "0002"}]},
            total=1,
            pages=1,
        )

        with self.assertRaisesRegex(ValueError, "must have a name"):
            refresh_monitor(self.database_path, adapter=adapter, observed_at=self.observed_at)

        self.assertEqual(SQLiteMonitorStore(self.database_path).list_monitored_products(), [])

    def test_unknown_purchased_total_fails_closed_before_persisting(self):
        adapter = _FakeMetroAdapter(
            {"favorites": [{**_product("0001", "2.99"), "quantity": 1}], "note": "Favorites may be stale."},
            error=UnsupportedOperation("Metro purchased-products total was missing or invalid"),
        )

        with self.assertRaisesRegex(UnsupportedOperation, "total"):
            refresh_monitor(self.database_path, adapter=adapter, observed_at=self.observed_at)

        self.assertEqual(SQLiteMonitorStore(self.database_path).list_monitored_products(), [])

    def test_command_prints_json_summary_without_live_mcp(self):
        adapter = _FakeMetroAdapter(
            {"favorites": [{**_product("0001", "2.99"), "quantity": 1}], "note": "Favorites may be stale."},
            {"language": "fr", "page": 1, "total": 0, "products": []},
            total=0,
            pages=1,
        )
        output = StringIO()

        with patch("grocery.monitor_refresh.MetroAdapter", return_value=adapter), redirect_stdout(output):
            result = main(["--db", str(self.database_path)])

        self.assertEqual(result, 0)
        self.assertEqual(json.loads(output.getvalue())["favorites"]["products_observed"], 1)


class MetroMonitorToolTests(unittest.TestCase):
    def test_favorites_wrapper_calls_only_the_read_only_tool(self):
        response = {"favorites": [], "note": "Favorites may be stale."}
        with patch("grocery.adapters.metro._call_tool", return_value=response) as call_tool:
            result = MetroAdapter().view_favorites()

        self.assertIs(result, response)
        call_tool.assert_called_once_with("view_favorites", {"language": "fr"})

    def test_purchased_wrapper_passes_requested_page_and_language(self):
        response = {"page": 2, "total": 0, "products": []}
        with patch("grocery.adapters.metro._call_tool", return_value=response) as call_tool:
            result = MetroAdapter().view_purchased_products(2)

        self.assertIs(result, response)
        call_tool.assert_called_once_with("view_purchased_products", {"page": 2, "language": "fr"})

    def test_purchased_wrapper_rejects_out_of_range_page_without_tool_call(self):
        with patch("grocery.adapters.metro._call_tool") as call_tool:
            with self.assertRaisesRegex(UnsupportedOperation, "page"):
                MetroAdapter().view_purchased_products(51)

        call_tool.assert_not_called()

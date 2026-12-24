import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from grocery.models import WishlistItem
from grocery.monitor_refresh import refresh_monitor
from grocery.storage import SQLiteMonitorStore
from grocery.wishlist import SQLiteWishlistStore


class _FakeMetroAdapter:
    def __init__(self, favorites, purchased=()):
        self.favorites = {"favorites": favorites, "note": None}
        self.purchased = {"products": list(purchased)}

    def view_monitor_snapshot(self):
        products = self.purchased["products"]
        return self.favorites, self.purchased, len(products), 1


class SQLiteWishlistStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "monitor.sqlite3"
        self.store = SQLiteWishlistStore(self.database_path)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_add_update_remove_and_list_use_exact_identity(self):
        self.store.add_or_update_item("metro", "00123", 2)
        self.store.add_or_update_item("duff", "00123", 5)
        self.store.add_or_update_item("metro", "00123", 4)

        expected = [
            WishlistItem(store="duff", product_code="00123", desired_quantity=5),
            WishlistItem(store="metro", product_code="00123", desired_quantity=4),
        ]
        self.assertEqual(self.store.list_items(), expected)
        self.assertEqual(SQLiteWishlistStore(self.database_path).list_items(), expected)
        self.assertTrue(self.store.remove_item("metro", "00123"))
        self.assertFalse(self.store.remove_item("metro", "00123"))
        self.assertEqual(
            self.store.list_items(),
            [WishlistItem(store="duff", product_code="00123", desired_quantity=5)],
        )

    def test_monitor_favorite_and_unfavorite_snapshots_do_not_change_wishlist(self):
        observed_at = datetime(2025, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
        code = "00123"
        favorite = {"code": code, "name": "Product", "price": "2.99", "quantity": 2}
        expected = [
            WishlistItem(store="duff", product_code=code, desired_quantity=7),
            WishlistItem(store="metro", product_code=code, desired_quantity=4),
        ]
        self.store.add_or_update_item("metro", code, 4)
        self.store.add_or_update_item("duff", code, 7)
        monitor = SQLiteMonitorStore(self.database_path)

        refresh_monitor(
            self.database_path,
            adapter=_FakeMetroAdapter([favorite]),
            observed_at=observed_at,
        )
        first_history = monitor.price_history(code)
        self.assertEqual(self.store.list_items(), expected)

        refresh_monitor(
            self.database_path,
            adapter=_FakeMetroAdapter([]),
            observed_at=observed_at + timedelta(minutes=1),
        )
        self.assertEqual(self.store.list_items(), expected)
        self.assertEqual(monitor.price_history(code), first_history)
        self.assertEqual(
            [source["source"] for source in monitor.list_monitored_products()[0]["sources"]],
            ["favorites"],
        )

        self.store.remove_item("metro", code)
        self.assertEqual(
            [source["source"] for source in monitor.list_monitored_products()[0]["sources"]],
            ["favorites"],
        )

    def test_favorite_snapshot_does_not_create_a_wishlist_item(self):
        favorite = {"code": "00123", "name": "Product", "price": "2.99", "quantity": 2}
        refresh_monitor(
            self.database_path,
            adapter=_FakeMetroAdapter([favorite]),
            observed_at=datetime(2025, 1, 2, tzinfo=timezone.utc),
        )
        self.assertEqual(self.store.list_items(), [])

    def test_legacy_favorite_state_is_neither_created_nor_modified(self):
        with sqlite3.connect(self.database_path) as connection:
            table = connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'wishlist_favorite_state'"
            ).fetchone()
        self.assertIsNone(table)

        legacy_path = Path(self.temporary_directory.name) / "legacy.sqlite3"
        with sqlite3.connect(legacy_path) as connection:
            connection.execute(
                """CREATE TABLE wishlist_favorite_state (
                     store TEXT NOT NULL, product_code TEXT NOT NULL, is_favorite INTEGER NOT NULL,
                     PRIMARY KEY (store, product_code))"""
            )
            connection.execute(
                "INSERT INTO wishlist_favorite_state VALUES ('metro', '00123', 1)"
            )
        legacy_store = SQLiteWishlistStore(legacy_path)
        legacy_store.add_or_update_item("metro", "00123", 4)
        with sqlite3.connect(legacy_path) as connection:
            state = connection.execute(
                "SELECT store, product_code, is_favorite FROM wishlist_favorite_state"
            ).fetchone()
        self.assertEqual(state, ("metro", "00123", 1))


if __name__ == "__main__":
    unittest.main()

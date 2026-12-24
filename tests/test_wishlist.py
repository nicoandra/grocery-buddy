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
    def __init__(self, favorites, purchased):
        self.favorites = {"favorites": favorites, "note": None}
        self.purchased = {"products": purchased}

    def view_monitor_snapshot(self):
        return self.favorites, self.purchased, len(self.purchased["products"]), 1


class SQLiteWishlistStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "monitor.sqlite3"
        self.store = SQLiteWishlistStore(self.database_path)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_add_or_update_uses_exact_store_and_product_code_identity(self):
        self.store.add_or_update_item("metro", "00123", 2)
        self.store.add_or_update_item("duff", "00123", 5)
        self.store.add_or_update_item("metro", "00123", 4)

        expected = [
            WishlistItem(store="duff", product_code="00123", desired_quantity=5),
            WishlistItem(store="metro", product_code="00123", desired_quantity=4),
        ]
        self.assertEqual(self.store.list_items(), expected)
        self.assertEqual(SQLiteWishlistStore(self.database_path).list_items(), expected)

    def test_favorite_transitions_are_one_way_and_removal_survives_repeated_snapshot(self):
        favorite = {"favorites": [{"code": "00123", "name": "Product", "quantity": 2}]}
        self.store.sync_favorites(favorite)
        expected = [WishlistItem(store="metro", product_code="00123", desired_quantity=2)]
        self.assertEqual(self.store.list_items(), expected)

        self.store.sync_favorites({"favorites": []})
        self.assertEqual(self.store.list_items(), expected)

        refavorited = {"favorites": [{"code": "00123", "name": "Product", "quantity": 5}]}
        self.store.sync_favorites(refavorited)
        refavorited_item = [WishlistItem(store="metro", product_code="00123", desired_quantity=5)]
        self.assertEqual(self.store.list_items(), refavorited_item)

        self.store.remove_item("metro", "00123")
        self.store = SQLiteWishlistStore(self.database_path)
        self.store.sync_favorites(refavorited)
        self.assertEqual(self.store.list_items(), [])
        self.store.sync_favorites({"favorites": []})
        self.assertEqual(self.store.list_items(), [])
        self.store.sync_favorites({"favorites": [{"code": "00123", "name": "Product", "quantity": 7}]})
        self.assertEqual(
            self.store.list_items(),
            [WishlistItem(store="metro", product_code="00123", desired_quantity=7)],
        )

    def test_monitor_and_wishlist_favorite_state_roll_back_together(self):
        observed_at = datetime(2025, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
        favorite = {"code": "00123", "name": "Product", "price": "2.99", "quantity": 2}
        refresh_monitor(
            self.database_path,
            adapter=_FakeMetroAdapter([favorite], []),
            observed_at=observed_at,
        )
        with sqlite3.connect(self.database_path) as connection:
            connection.execute(
                """CREATE TRIGGER fail_favorite_state_update
                   BEFORE UPDATE OF is_favorite ON wishlist_favorite_state
                   WHEN OLD.is_favorite = 1 AND NEW.is_favorite = 0
                   BEGIN SELECT RAISE(ABORT, 'injected state failure'); END"""
            )

        with self.assertRaisesRegex(sqlite3.IntegrityError, "injected state failure"):
            refresh_monitor(
                self.database_path,
                adapter=_FakeMetroAdapter([], []),
                observed_at=observed_at + timedelta(minutes=1),
            )

        monitor = SQLiteMonitorStore(self.database_path)
        self.assertEqual(monitor.list_monitored_products()[0]["sources"][0]["source"], "favorites")
        self.assertEqual(
            self.store.list_items(),
            [WishlistItem(store="metro", product_code="00123", desired_quantity=2)],
        )
        with sqlite3.connect(self.database_path) as connection:
            state = connection.execute(
                "SELECT is_favorite FROM wishlist_favorite_state WHERE store = 'metro' AND product_code = '00123'"
            ).fetchone()
        self.assertEqual(state, (1,))

    def test_first_refresh_preserves_quantity_for_preexisting_favorite(self):
        observed_at = datetime(2025, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
        favorite = {"code": "00123", "name": "Product", "price": "2.99", "quantity": 2}
        monitor = SQLiteMonitorStore(self.database_path)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [favorite]},
            observed_at=observed_at,
        )
        self.store.add_or_update_item("metro", "00123", 4)

        refresh_monitor(
            self.database_path,
            adapter=_FakeMetroAdapter([favorite], []),
            observed_at=observed_at + timedelta(minutes=1),
        )

        self.assertEqual(
            self.store.list_items(),
            [WishlistItem(store="metro", product_code="00123", desired_quantity=4)],
        )

    def test_monitor_refresh_preserves_history_and_syncs_favorite_boundaries(self):
        observed_at = datetime(2025, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
        code = "00123"
        favorite = {"code": code, "name": "Product", "price": "2.99", "quantity": 2}
        purchased = {key: value for key, value in favorite.items() if key != "quantity"}

        refresh_monitor(
            self.database_path,
            adapter=_FakeMetroAdapter([favorite], []),
            observed_at=observed_at,
        )
        wishlist = SQLiteWishlistStore(self.database_path)
        monitor = SQLiteMonitorStore(self.database_path)
        self.assertEqual(wishlist.list_items(), [WishlistItem(store="metro", product_code=code, desired_quantity=2)])
        first_history = monitor.price_history(code)

        wishlist.remove_item("metro", code)
        refresh_monitor(
            self.database_path,
            adapter=_FakeMetroAdapter([favorite], []),
            observed_at=observed_at + timedelta(minutes=1),
        )
        self.assertEqual(wishlist.list_items(), [])
        second_history = monitor.price_history(code)
        self.assertEqual(second_history[: len(first_history)], first_history)
        self.assertEqual(len(second_history), len(first_history) + 1)
        self.assertEqual(monitor.list_monitored_products()[0]["sources"][0]["source"], "favorites")

        refresh_monitor(
            self.database_path,
            adapter=_FakeMetroAdapter([], [purchased]),
            observed_at=observed_at + timedelta(minutes=2),
        )
        self.assertEqual(wishlist.list_items(), [])
        self.assertEqual(
            [source["source"] for source in monitor.list_monitored_products()[0]["sources"]],
            ["purchased"],
        )
        third_history = monitor.price_history(code)
        self.assertEqual(third_history[: len(second_history)], second_history)
        self.assertEqual(len(third_history), len(second_history) + 1)

        refavorited = {**favorite, "quantity": 5}
        refresh_monitor(
            self.database_path,
            adapter=_FakeMetroAdapter([refavorited], []),
            observed_at=observed_at + timedelta(minutes=3),
        )
        self.assertEqual(
            wishlist.list_items(),
            [WishlistItem(store="metro", product_code=code, desired_quantity=5)],
        )
        fourth_history = monitor.price_history(code)
        self.assertEqual(fourth_history[: len(third_history)], third_history)
        self.assertEqual(len(fourth_history), len(third_history) + 1)


if __name__ == "__main__":
    unittest.main()

import sqlite3
import tempfile
import unittest
from pathlib import Path

from grocery.models import SimulatedCartItem
from grocery.simulated_cart import SQLiteSimulatedCartStore
from grocery.wishlist import SQLiteWishlistStore


class SimulatedCartPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "watchlist.sqlite3"
        self.wishlist = SQLiteWishlistStore(self.database_path)
        self.cart = SQLiteSimulatedCartStore(self.database_path)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_move_persists_both_quantities_and_removes_only_exact_wishlist_identity(self):
        item = self.wishlist.add_or_update_item("metro", "000123", 2)
        other_store_item = self.wishlist.add_or_update_item("duff", "000123", 4)

        moved = self.cart.move_item(item, effective_quantity=3)

        expected = SimulatedCartItem(
            store="metro",
            product_code="000123",
            desired_quantity=2,
            effective_quantity=3,
        )
        self.assertEqual(moved, expected)
        self.assertEqual(SQLiteSimulatedCartStore(self.database_path).list_items(), [expected])
        self.assertEqual(self.wishlist.list_items(), [other_store_item])

    def test_failed_cart_write_keeps_the_wishlist_item_and_writes_no_cart_item(self):
        item = self.wishlist.add_or_update_item("metro", "000123", 2)
        connection = sqlite3.connect(self.database_path)
        try:
            connection.execute(
                """CREATE TRIGGER reject_simulated_cart_insert
                   BEFORE INSERT ON simulated_cart_item
                   BEGIN SELECT RAISE(ABORT, 'simulated cart write rejected'); END"""
            )
        finally:
            connection.close()

        with self.assertRaises(sqlite3.IntegrityError):
            self.cart.move_item(item, effective_quantity=2)

        self.assertEqual(self.wishlist.get_item("metro", "000123"), item)
        self.assertEqual(self.cart.list_items(), [])


if __name__ == "__main__":
    unittest.main()

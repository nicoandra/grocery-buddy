from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from grocery.models import WishlistItem


_SCHEMA = """
CREATE TABLE IF NOT EXISTS wishlist_item (
    store TEXT NOT NULL,
    product_code TEXT NOT NULL,
    desired_quantity INTEGER NOT NULL CHECK (desired_quantity >= 1),
    PRIMARY KEY (store, product_code)
);
"""


class SQLiteWishlistStore:
    """Persist explicit local wishlist changes independently of monitor state."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.executescript(_SCHEMA)

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def add_or_update_item(
        self,
        store: str,
        product_code: str,
        desired_quantity: int,
    ) -> WishlistItem:
        item = self._validated_item(store, product_code, desired_quantity)
        with self._connection() as connection:
            self._write_item(connection, item)
        return item

    def remove_item(self, store: str, product_code: str) -> bool:
        self._validate_identity(store, product_code)
        with self._connection() as connection:
            cursor = connection.execute(
                "DELETE FROM wishlist_item WHERE store = ? AND product_code = ?",
                (store, product_code),
            )
            return cursor.rowcount > 0

    def list_items(self) -> list[WishlistItem]:
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT store, product_code, desired_quantity
                   FROM wishlist_item ORDER BY store, product_code"""
            ).fetchall()
        return [
            WishlistItem(
                store=row["store"],
                product_code=row["product_code"],
                desired_quantity=row["desired_quantity"],
            )
            for row in rows
        ]

    @staticmethod
    def _validate_identity(store: str, product_code: str) -> None:
        if not isinstance(store, str) or not store.strip():
            raise ValueError("store must be a non-empty string")
        if not isinstance(product_code, str) or not product_code.strip():
            raise ValueError("product_code must be a non-empty string")

    @classmethod
    def _validated_item(
        cls,
        store: str,
        product_code: str,
        desired_quantity: int,
    ) -> WishlistItem:
        cls._validate_identity(store, product_code)
        if type(desired_quantity) is not int or desired_quantity < 1:
            raise ValueError("desired_quantity must be a positive integer")
        return WishlistItem(
            store=store,
            product_code=product_code,
            desired_quantity=desired_quantity,
        )

    @staticmethod
    def _write_item(connection: sqlite3.Connection, item: WishlistItem) -> None:
        connection.execute(
            """INSERT INTO wishlist_item (store, product_code, desired_quantity)
               VALUES (?, ?, ?)
               ON CONFLICT (store, product_code) DO UPDATE SET
                 desired_quantity = excluded.desired_quantity""",
            (item.store, item.product_code, item.desired_quantity),
        )

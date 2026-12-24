from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager, nullcontext
from pathlib import Path

from grocery.models import WishlistItem


_SCHEMA = """
CREATE TABLE IF NOT EXISTS wishlist_item (
    store TEXT NOT NULL,
    product_code TEXT NOT NULL,
    desired_quantity INTEGER NOT NULL CHECK (desired_quantity >= 1),
    PRIMARY KEY (store, product_code)
);

CREATE TABLE IF NOT EXISTS wishlist_favorite_state (
    store TEXT NOT NULL,
    product_code TEXT NOT NULL,
    is_favorite INTEGER NOT NULL CHECK (is_favorite IN (0, 1)),
    PRIMARY KEY (store, product_code)
);
"""


class SQLiteWishlistStore:
    """Persist local wishlist items and the last observed favorite snapshot."""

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

    def sync_favorites(
        self,
        response: Mapping[str, object],
        *,
        connection: sqlite3.Connection | None = None,
        initialize_state: bool = True,
    ) -> None:
        """Apply one complete favorite snapshot without replaying unchanged items."""
        products = response.get("favorites")
        if not isinstance(products, Sequence) or isinstance(products, (str, bytes, bytearray)):
            raise ValueError("favorite response must contain a favorites list")

        favorites: list[tuple[str, int]] = []
        seen_codes: set[str] = set()
        for product in products:
            if not isinstance(product, Mapping):
                raise ValueError("favorite product must be an object")
            product_code = product.get("code")
            if not isinstance(product_code, str) or not product_code.strip():
                raise ValueError("favorite product code must be a non-empty string")
            if product_code in seen_codes:
                raise ValueError(f"favorite response contains duplicate product code {product_code}")
            seen_codes.add(product_code)

            quantity = product.get("quantity")
            if quantity is None:
                desired_quantity = 1
            elif type(quantity) is int and quantity >= 1:
                desired_quantity = quantity
            else:
                raise ValueError(f"favorite quantity for product {product_code} must be a positive integer")
            favorites.append((product_code, desired_quantity))

        transaction = self._connection() if connection is None else nullcontext(connection)
        with transaction as connection:
            if initialize_state:
                self.initialize_transition_state(connection)
            current_codes = {product_code for product_code, _ in favorites}
            active_rows = connection.execute(
                """SELECT product_code FROM wishlist_favorite_state
                   WHERE store = 'metro' AND is_favorite = 1"""
            ).fetchall()
            for row in active_rows:
                if row["product_code"] not in current_codes:
                    connection.execute(
                        """UPDATE wishlist_favorite_state SET is_favorite = 0
                           WHERE store = 'metro' AND product_code = ?""",
                        (row["product_code"],),
                    )

            for product_code, desired_quantity in favorites:
                state = connection.execute(
                    """SELECT is_favorite FROM wishlist_favorite_state
                       WHERE store = 'metro' AND product_code = ?""",
                    (product_code,),
                ).fetchone()
                if state is None or state["is_favorite"] == 0:
                    item = WishlistItem(
                        store="metro",
                        product_code=product_code,
                        desired_quantity=desired_quantity,
                    )
                    self._write_item(connection, item)
                connection.execute(
                    """INSERT INTO wishlist_favorite_state (store, product_code, is_favorite)
                       VALUES ('metro', ?, 1)
                       ON CONFLICT (store, product_code) DO UPDATE SET is_favorite = 1""",
                    (product_code,),
                )

    def initialize_transition_state(self, connection: sqlite3.Connection) -> None:
        monitored_sources = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'monitor_source'"
        ).fetchone()
        if monitored_sources is None:
            return
        tracked_state = connection.execute(
            "SELECT 1 FROM wishlist_favorite_state LIMIT 1"
        ).fetchone()
        if tracked_state is None:
            connection.execute(
                """INSERT INTO wishlist_favorite_state (store, product_code, is_favorite)
                   SELECT store, product_code, 1 FROM monitor_source
                   WHERE store = 'metro' AND source = 'favorites'"""
            )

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

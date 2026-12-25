from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from grocery.models import (
    SimulatedCartItem,
    WishlistItem,
    WishlistReadinessSnapshot,
)
from grocery.wishlist import SQLiteWishlistStore


_CART_SCHEMA = """
CREATE TABLE IF NOT EXISTS simulated_cart_item (
    store TEXT NOT NULL,
    product_code TEXT NOT NULL,
    desired_quantity INTEGER NOT NULL CHECK (desired_quantity >= 1),
    effective_quantity INTEGER NOT NULL CHECK (effective_quantity >= 1),
    PRIMARY KEY (store, product_code)
);
"""


class WishlistItemChangedError(RuntimeError):
    """The active wishlist item changed after its readiness was evaluated."""


class ReadinessSnapshotChangedError(RuntimeError):
    """The monitor observation or current offer batch changed before the move."""


class SimulatedCartItemConflictError(RuntimeError):
    """A different cart record already exists for this exact identity."""


class SQLiteSimulatedCartStore:
    """Persist local simulated-cart items independently of monitor state."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.executescript(_CART_SCHEMA)

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def move_item(
        self,
        item: WishlistItem,
        *,
        effective_quantity: int,
        readiness_snapshot: WishlistReadinessSnapshot | None = None,
    ) -> SimulatedCartItem:
        if not isinstance(item, WishlistItem):
            raise ValueError("item must be a WishlistItem")
        SQLiteWishlistStore._validated_item(
            item.store,
            item.product_code,
            item.desired_quantity,
            item.mode,
            item.rules,
        )
        if type(effective_quantity) is not int or effective_quantity < 1:
            raise ValueError("effective_quantity must be a positive integer")
        if readiness_snapshot is not None:
            self._validate_readiness_snapshot(readiness_snapshot)

        rules_json = SQLiteWishlistStore._encode_rules(item.rules)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current = connection.execute(
                """SELECT desired_quantity, mode, rules_json FROM wishlist_item
                   WHERE store = ? AND product_code = ?""",
                (item.store, item.product_code),
            ).fetchone()
            if (
                current is None
                or current["desired_quantity"] != item.desired_quantity
                or current["mode"] != item.mode
                or current["rules_json"] != rules_json
            ):
                raise WishlistItemChangedError("wishlist item changed before it could be moved")

            if readiness_snapshot is not None:
                observation = connection.execute(
                    """SELECT id FROM price_observation
                       WHERE store = ? AND product_code = ?
                       ORDER BY id DESC LIMIT 1""",
                    (item.store, item.product_code),
                ).fetchone()
                current_observation_id = None if observation is None else observation["id"]
                current_batch = None
                if current_observation_id is not None:
                    current_batch = connection.execute(
                        """SELECT id FROM wishlist_offer_batch
                           WHERE store = ? AND product_code = ? AND observation_id = ?""",
                        (item.store, item.product_code, current_observation_id),
                    ).fetchone()
                current_batch_id = None if current_batch is None else current_batch["id"]
                if (
                    current_observation_id != readiness_snapshot.current_observation_id
                    or current_batch_id != readiness_snapshot.current_offer_batch_id
                ):
                    raise ReadinessSnapshotChangedError(
                        "monitor observation or current offer batch changed before the move"
                    )

            existing = connection.execute(
                """SELECT desired_quantity, effective_quantity
                   FROM simulated_cart_item WHERE store = ? AND product_code = ?""",
                (item.store, item.product_code),
            ).fetchone()
            if existing is not None:
                if (
                    existing["desired_quantity"] != item.desired_quantity
                    or existing["effective_quantity"] != effective_quantity
                ):
                    raise SimulatedCartItemConflictError(
                        "a different simulated-cart item already exists for this identity"
                    )
                cart_item = SimulatedCartItem(
                    store=item.store,
                    product_code=item.product_code,
                    desired_quantity=existing["desired_quantity"],
                    effective_quantity=existing["effective_quantity"],
                )
            else:
                connection.execute(
                    """INSERT INTO simulated_cart_item (
                           store, product_code, desired_quantity, effective_quantity
                       ) VALUES (?, ?, ?, ?)""",
                    (item.store, item.product_code, item.desired_quantity, effective_quantity),
                )
                cart_item = SimulatedCartItem(
                    store=item.store,
                    product_code=item.product_code,
                    desired_quantity=item.desired_quantity,
                    effective_quantity=effective_quantity,
                )

            removed = connection.execute(
                """DELETE FROM wishlist_item
                   WHERE store = ? AND product_code = ? AND desired_quantity = ?
                     AND mode = ? AND rules_json = ?""",
                (
                    item.store,
                    item.product_code,
                    item.desired_quantity,
                    item.mode,
                    rules_json,
                ),
            )
            if removed.rowcount != 1:
                raise WishlistItemChangedError("wishlist item changed before it could be moved")

        return cart_item

    @staticmethod
    def _validate_readiness_snapshot(snapshot: WishlistReadinessSnapshot) -> None:
        if not isinstance(snapshot, WishlistReadinessSnapshot):
            raise ValueError("readiness_snapshot must be a WishlistReadinessSnapshot")
        for value in (snapshot.current_observation_id, snapshot.current_offer_batch_id):
            if value is not None and (type(value) is not int or value < 1):
                raise ValueError("snapshot identifiers must be positive integers")
        if snapshot.current_offer_batch_id is not None and snapshot.current_observation_id is None:
            raise ValueError("a current offer batch requires a current observation")

    def get_item(self, store: str, product_code: str) -> SimulatedCartItem | None:
        SQLiteWishlistStore._validate_identity(store, product_code)
        with self._connection() as connection:
            row = connection.execute(
                """SELECT store, product_code, desired_quantity, effective_quantity
                   FROM simulated_cart_item WHERE store = ? AND product_code = ?""",
                (store, product_code),
            ).fetchone()
        return None if row is None else SimulatedCartItem(**dict(row))

    def list_items(self) -> list[SimulatedCartItem]:
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT store, product_code, desired_quantity, effective_quantity
                   FROM simulated_cart_item ORDER BY store, product_code"""
            ).fetchall()
        return [SimulatedCartItem(**dict(row)) for row in rows]

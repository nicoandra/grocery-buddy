from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

_TOOL_SOURCES = {
    "view_favorites": ("favorites", "favorites"),
    "view_purchased_products": ("purchased", "products"),
}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS monitor_product (
    store TEXT NOT NULL,
    product_code TEXT NOT NULL,
    name TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    PRIMARY KEY (store, product_code)
);

CREATE TABLE IF NOT EXISTS monitor_source (
    store TEXT NOT NULL,
    product_code TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('favorites', 'purchased')),
    saved_quantity INTEGER CHECK (saved_quantity IS NULL OR saved_quantity >= 1),
    last_seen_at TEXT NOT NULL,
    PRIMARY KEY (store, product_code, source),
    FOREIGN KEY (store, product_code)
        REFERENCES monitor_product (store, product_code) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS price_observation (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    store TEXT NOT NULL,
    product_code TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('favorites', 'purchased')),
    observed_at TEXT NOT NULL,
    price_minor INTEGER CHECK (price_minor IS NULL OR price_minor >= 0),
    regular_price_minor INTEGER CHECK (regular_price_minor IS NULL OR regular_price_minor >= 0),
    currency TEXT NOT NULL,
    on_sale INTEGER CHECK (on_sale IS NULL OR on_sale IN (0, 1)),
    payload_json TEXT NOT NULL CHECK (json_valid(payload_json)),
    FOREIGN KEY (store, product_code)
        REFERENCES monitor_product (store, product_code) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS price_observation_product_time
    ON price_observation (store, product_code, observed_at, id);
"""


def _timestamp(value: datetime | None) -> str:
    if value is None:
        value = datetime.now(timezone.utc)
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("observed_at must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _minor_units(value: object, field: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"{field} must be a non-negative CAD amount")
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field} must be a non-negative CAD amount") from None
    if not amount.is_finite() or amount < 0:
        raise ValueError(f"{field} must be a non-negative CAD amount")
    cents = amount * 100
    if cents != cents.to_integral_value():
        raise ValueError(f"{field} must have no more than two fractional digits")
    return int(cents)


def _optional_bool(product: Mapping[str, object], field: str) -> int | None:
    value = product.get(field)
    if value is None:
        return None
    if type(value) is not bool:
        raise ValueError(f"{field} must be a boolean when present")
    return int(value)


class SQLiteMonitorStore:
    """Persist Metro monitor membership and append-only price observations."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.executescript(_SCHEMA)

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

    def ingest_response(
        self,
        tool_name: str,
        response: Mapping[str, object],
        *,
        observed_at: datetime | None = None,
    ) -> int:
        """Ingest one structured favorites or purchased-products response."""
        return self.ingest_responses(((tool_name, response),), observed_at=observed_at)[0]

    def ingest_responses(
        self,
        responses: Sequence[tuple[str, Mapping[str, object]]],
        *,
        observed_at: datetime | None = None,
        before_ingest: Callable[[sqlite3.Connection], None] | None = None,
        after_ingest: Callable[[sqlite3.Connection], None] | None = None,
    ) -> list[int]:
        """Ingest monitor sources and local companion writes in one SQLite transaction."""
        captured_at = _timestamp(observed_at)
        batches = [self._prepare_response(tool_name, response) for tool_name, response in responses]
        with self._connection() as connection:
            if before_ingest is not None:
                before_ingest(connection)
            for source, prepared in batches:
                if source == "favorites":
                    current_codes = {item[0] for item in prepared}
                    previous_favorites = connection.execute(
                        """SELECT product_code FROM monitor_source
                           WHERE store = 'metro' AND source = 'favorites'"""
                    ).fetchall()
                    for previous in previous_favorites:
                        if previous["product_code"] not in current_codes:
                            connection.execute(
                                """DELETE FROM monitor_source
                                   WHERE store = 'metro' AND product_code = ? AND source = 'favorites'""",
                                (previous["product_code"],),
                            )
                for code, name, saved_quantity, price_minor, regular_price_minor, on_sale, payload_json in prepared:
                    connection.execute(
                        """INSERT INTO monitor_product (store, product_code, name, first_seen_at, last_seen_at)
                           VALUES ('metro', ?, ?, ?, ?)
                           ON CONFLICT (store, product_code) DO UPDATE SET
                             name = excluded.name,
                             first_seen_at = MIN(monitor_product.first_seen_at, excluded.first_seen_at),
                             last_seen_at = MAX(monitor_product.last_seen_at, excluded.last_seen_at)""",
                        (code, name, captured_at, captured_at),
                    )
                    connection.execute(
                        """INSERT INTO monitor_source (store, product_code, source, saved_quantity, last_seen_at)
                           VALUES ('metro', ?, ?, ?, ?)
                           ON CONFLICT (store, product_code, source) DO UPDATE SET
                             saved_quantity = excluded.saved_quantity,
                             last_seen_at = MAX(monitor_source.last_seen_at, excluded.last_seen_at)""",
                        (code, source, saved_quantity, captured_at),
                    )
                    connection.execute(
                        """INSERT INTO price_observation (
                             store, product_code, source, observed_at, price_minor,
                             regular_price_minor, currency, on_sale, payload_json
                           ) VALUES ('metro', ?, ?, ?, ?, ?, 'CAD', ?, ?)""",
                        (code, source, captured_at, price_minor, regular_price_minor, on_sale, payload_json),
                    )
            if after_ingest is not None:
                after_ingest(connection)
        return [len(prepared) for _, prepared in batches]

    def _prepare_response(
        self,
        tool_name: str,
        response: Mapping[str, object],
    ) -> tuple[str, list[tuple[str, str, int | None, int | None, int | None, int | None, str]]]:
        try:
            source, products_key = _TOOL_SOURCES[tool_name]
        except KeyError:
            raise ValueError(f"unsupported Metro monitor tool: {tool_name}") from None
        if not isinstance(response, Mapping):
            raise ValueError("Metro monitor response must be an object")
        products = response.get(products_key)
        if not isinstance(products, Sequence) or isinstance(products, (str, bytes, bytearray)):
            raise ValueError(f"Metro {tool_name} response must contain a {products_key} list")

        prepared: list[tuple[str, str, int | None, int | None, int | None, int | None, str]] = []
        seen_codes: set[str] = set()
        for product in products:
            if not isinstance(product, Mapping):
                raise ValueError("Metro monitor product must be an object")
            code = product.get("code")
            name = product.get("name")
            if not isinstance(code, str) or not code.strip():
                raise ValueError("Metro monitor product code must be a non-empty string")
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"Metro monitor product {code} must have a name")
            if code in seen_codes:
                raise ValueError(f"Metro monitor response contains duplicate product code {code}")
            seen_codes.add(code)

            saved_quantity = None
            if source == "favorites":
                quantity = product.get("quantity")
                if quantity is not None:
                    if type(quantity) is not int or quantity < 1:
                        raise ValueError(f"favorite quantity for product {code} must be a positive integer")
                    saved_quantity = quantity

            price_minor = _minor_units(product.get("price"), "price")
            regular_price_minor = _minor_units(product.get("regular_price"), "regular_price")
            on_sale = _optional_bool(product, "on_sale")
            payload_json = json.dumps(dict(product), ensure_ascii=False, separators=(",", ":"), default=str)
            prepared.append((code, name.strip(), saved_quantity, price_minor, regular_price_minor, on_sale, payload_json))
        return source, prepared

    def list_monitored_products(self) -> list[dict[str, object]]:
        with self._connection() as connection:
            products = connection.execute(
                """SELECT store, product_code, name, first_seen_at, last_seen_at
                   FROM monitor_product ORDER BY store, product_code"""
            ).fetchall()
            result = []
            for product in products:
                sources = connection.execute(
                    """SELECT source, saved_quantity, last_seen_at
                       FROM monitor_source WHERE store = ? AND product_code = ? ORDER BY source""",
                    (product["store"], product["product_code"]),
                ).fetchall()
                result.append({
                    **dict(product),
                    "sources": [dict(source) for source in sources],
                })
            return result

    def price_history(self, product_code: str, *, store: str = "metro") -> list[dict[str, object]]:
        if not isinstance(product_code, str) or not product_code.strip():
            raise ValueError("product_code must be a non-empty string")
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT id, store, product_code, source, observed_at, price_minor,
                          regular_price_minor, currency, on_sale,
                          json_extract(payload_json, '$.size') AS size,
                          json_extract(payload_json, '$.unit_price') AS unit_price,
                          json_extract(payload_json, '$.price_text') AS price_text,
                          json_extract(payload_json, '$.is_weighted') AS is_weighted,
                          payload_json
                   FROM price_observation
                   WHERE store = ? AND product_code = ?
                   ORDER BY observed_at, id""",
                (store, product_code),
            ).fetchall()
            return [
                {
                    **{key: row[key] for key in (
                        "id", "store", "product_code", "source", "observed_at", "price_minor",
                        "regular_price_minor", "currency", "on_sale", "size", "unit_price",
                        "price_text", "is_weighted",
                    )},
                    "on_sale": None if row["on_sale"] is None else bool(row["on_sale"]),
                    "is_weighted": None if row["is_weighted"] is None else bool(row["is_weighted"]),
                    "payload": json.loads(row["payload_json"]),
                }
                for row in rows
            ]

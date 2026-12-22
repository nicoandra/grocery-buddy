from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from grocery.adapters.base import UnsupportedOperation
from grocery.adapters.metro import MetroAdapter
from grocery.storage import SQLiteMonitorStore

_DEFAULT_DATABASE_PATH = ".local/metro-monitor.sqlite3"
_MAX_PURCHASED_PAGES = 50


def _purchased_page(response: object, requested_page: int) -> tuple[int, list[Mapping[str, object]]]:
    if not isinstance(response, Mapping):
        raise UnsupportedOperation("Metro purchased-products response was not an object")
    page = response.get("page")
    if type(page) is not int or page != requested_page:
        raise UnsupportedOperation("Metro returned an unexpected purchased-products page")
    total = response.get("total")
    if type(total) is not int or total < 0:
        raise UnsupportedOperation("Metro purchased-products total was missing or invalid")
    products = response.get("products")
    if not isinstance(products, Sequence) or isinstance(products, (str, bytes, bytearray)):
        raise UnsupportedOperation("Metro purchased-products response did not contain a product list")
    if any(not isinstance(product, Mapping) for product in products):
        raise UnsupportedOperation("Metro purchased-products page contained an invalid product")
    return total, list(products)


def _all_purchased_products(adapter: MetroAdapter) -> tuple[dict[str, object], int, int]:
    first_page = adapter.view_purchased_products(1)
    total, products = _purchased_page(first_page, 1)
    if total == 0:
        if products:
            raise UnsupportedOperation("Metro reported zero purchased products but returned products")
        return {**first_page, "products": products}, total, 1
    if not products or len(products) > total:
        raise UnsupportedOperation("Metro returned an incomplete purchased-products page")

    page = 1
    while len(products) < total:
        if page >= _MAX_PURCHASED_PAGES:
            raise UnsupportedOperation("Metro purchased-products pagination exceeded 50 pages")
        page += 1
        response = adapter.view_purchased_products(page)
        page_total, page_products = _purchased_page(response, page)
        if page_total != total:
            raise UnsupportedOperation("Metro purchased-products total changed during pagination")
        if not page_products:
            raise UnsupportedOperation("Metro purchased-products pagination is incomplete; the reported total was not reached")
        products.extend(page_products)
        if len(products) > total:
            raise UnsupportedOperation("Metro purchased-products pages exceeded the reported total")

    return {**first_page, "products": products}, total, page


def refresh_monitor(
    database_path: str | Path = _DEFAULT_DATABASE_PATH,
    *,
    adapter: MetroAdapter | None = None,
    observed_at: datetime | None = None,
) -> dict[str, object]:
    """Fetch the read-only Metro monitor sources and append one timestamped snapshot."""
    store = SQLiteMonitorStore(database_path)
    metro = adapter or MetroAdapter()
    favorites_response = metro.view_favorites()
    purchased_response, purchased_total, purchased_pages = _all_purchased_products(metro)
    captured_at = observed_at or datetime.now(timezone.utc)
    if captured_at.tzinfo is None or captured_at.utcoffset() is None:
        raise ValueError("observed_at must be timezone-aware")
    captured_at = captured_at.astimezone(timezone.utc)
    timestamp = captured_at.isoformat().replace("+00:00", "Z")

    favorites_count = store.ingest_response("view_favorites", favorites_response, observed_at=captured_at)
    purchased_count = store.ingest_response(
        "view_purchased_products", purchased_response, observed_at=captured_at
    )
    note = favorites_response.get("note")
    return {
        "database": str(Path(database_path)),
        "observed_at": timestamp,
        "favorites": {
            "products_observed": favorites_count,
            "freshness_note": note if isinstance(note, str) else None,
        },
        "purchased": {
            "products_observed": purchased_count,
            "total_products": purchased_total,
            "pages_fetched": purchased_pages,
        },
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="grocery-monitor-refresh",
        description=(
            "Fetch current Metro favorites and purchased-product prices through read-only MCP tools "
            "and append them to local SQLite history."
        ),
    )
    parser.add_argument("--db", default=_DEFAULT_DATABASE_PATH, help="SQLite database path")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        result = refresh_monitor(args.db)
    except (UnsupportedOperation, ValueError, OSError, sqlite3.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

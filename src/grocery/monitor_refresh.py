from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from grocery.adapters.base import UnsupportedOperation
from grocery.adapters.metro import MetroAdapter
from grocery.storage import SQLiteMonitorStore
from grocery.wishlist import SQLiteWishlistStore

_DEFAULT_DATABASE_PATH = ".local/metro-monitor.sqlite3"


def refresh_monitor(
    database_path: str | Path = _DEFAULT_DATABASE_PATH,
    *,
    adapter: MetroAdapter | None = None,
    observed_at: datetime | None = None,
) -> dict[str, object]:
    """Fetch the read-only Metro monitor sources and append one timestamped snapshot."""
    metro = adapter or MetroAdapter()
    favorites_response, purchased_response, purchased_total, purchased_pages = metro.view_monitor_snapshot()
    captured_at = observed_at or datetime.now(timezone.utc)
    if captured_at.tzinfo is None or captured_at.utcoffset() is None:
        raise ValueError("observed_at must be timezone-aware")
    captured_at = captured_at.astimezone(timezone.utc)
    timestamp = captured_at.isoformat().replace("+00:00", "Z")

    store = SQLiteMonitorStore(database_path)
    wishlist_store = SQLiteWishlistStore(database_path)

    def initialize_wishlist_state(connection: sqlite3.Connection) -> None:
        wishlist_store.initialize_transition_state(connection)

    def sync_wishlist(connection: sqlite3.Connection) -> None:
        wishlist_store.sync_favorites(
            favorites_response,
            connection=connection,
            initialize_state=False,
        )

    favorites_count, purchased_count = store.ingest_responses(
        [
            ("view_favorites", favorites_response),
            ("view_purchased_products", purchased_response),
        ],
        observed_at=captured_at,
        before_ingest=initialize_wishlist_state,
        after_ingest=sync_wishlist,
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

from __future__ import annotations

import argparse
import ipaddress
import json
import re
import sqlite3
import sys
from collections.abc import Sequence
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit


_DEFAULT_DATABASE_PATH = ".local/metro-monitor.sqlite3"
_STORE = "metro"
_PRODUCT_CODE = re.compile(r"[0-9]{1,14}\Z")
_INVALID_PERCENT_ESCAPE = re.compile(r"%(?![0-9A-Fa-f]{2})")


@contextmanager
def _read_only_connection(database_path: Path):
    """Open an existing database without creating it or initializing its schema."""
    database_uri = database_path.expanduser().resolve(strict=False).as_uri() + "?mode=ro"
    connection = sqlite3.connect(database_uri, uri=True, timeout=1.0)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only = ON")
        yield connection
    finally:
        connection.close()


def _sale_flag(value: object) -> bool | None:
    return None if value is None else bool(value)


def _price_point(
    current_price_minor: object,
    regular_price_minor: object,
    currency: object,
    on_sale: object,
    source: object,
    observed_at: object,
) -> dict[str, object]:
    return {
        "current_price_minor": current_price_minor,
        "regular_price_minor": regular_price_minor,
        "currency": currency,
        "on_sale": _sale_flag(on_sale),
        "source": source,
        "observed_at": observed_at,
    }


def _list_products(database_path: Path) -> list[dict[str, object]]:
    with _read_only_connection(database_path) as connection:
        products = connection.execute(
            """SELECT product.product_code, product.name, product.first_seen_at, product.last_seen_at,
                      latest.price_minor AS latest_price_minor,
                      latest.regular_price_minor AS latest_regular_price_minor,
                      latest.currency AS latest_currency,
                      latest.on_sale AS latest_on_sale,
                      latest.source AS latest_source,
                      latest.observed_at AS latest_observed_at
               FROM monitor_product AS product
               LEFT JOIN price_observation AS latest
                 ON latest.id = (
                     SELECT observation.id
                     FROM price_observation AS observation
                     WHERE observation.store = product.store
                       AND observation.product_code = product.product_code
                     ORDER BY observation.observed_at DESC, observation.id DESC
                     LIMIT 1
                 )
               WHERE product.store = ?
               ORDER BY product.product_code""",
            (_STORE,),
        ).fetchall()
        source_rows = connection.execute(
            """SELECT product_code, source
               FROM monitor_source
               WHERE store = ?
               ORDER BY product_code, source""",
            (_STORE,),
        ).fetchall()

    sources_by_product: dict[str, list[str]] = {}
    for source_row in source_rows:
        sources_by_product.setdefault(source_row["product_code"], []).append(source_row["source"])

    result: list[dict[str, object]] = []
    for product in products:
        latest_price = None
        if product["latest_observed_at"] is not None:
            latest_price = _price_point(
                product["latest_price_minor"],
                product["latest_regular_price_minor"],
                product["latest_currency"],
                product["latest_on_sale"],
                product["latest_source"],
                product["latest_observed_at"],
            )
        result.append({
            "product_code": product["product_code"],
            "name": product["name"],
            "sources": sources_by_product.get(product["product_code"], []),
            "first_seen_at": product["first_seen_at"],
            "last_seen_at": product["last_seen_at"],
            "latest_price": latest_price,
        })
    return result


def _product_history(database_path: Path, product_code: str) -> list[dict[str, object]] | None:
    with _read_only_connection(database_path) as connection:
        product = connection.execute(
            "SELECT 1 FROM monitor_product WHERE store = ? AND product_code = ?",
            (_STORE, product_code),
        ).fetchone()
        if product is None:
            return None
        rows = connection.execute(
            """SELECT price_minor, regular_price_minor, currency, on_sale, source, observed_at
               FROM price_observation
               WHERE store = ? AND product_code = ?
               ORDER BY observed_at, id""",
            (_STORE, product_code),
        ).fetchall()
        return [
            _price_point(
                row["price_minor"],
                row["regular_price_minor"],
                row["currency"],
                row["on_sale"],
                row["source"],
                row["observed_at"],
            )
            for row in rows
        ]


def _validate_loopback_origin(origin: object) -> str:
    if not isinstance(origin, str):
        raise ValueError("allowed origins must be loopback HTTP origins")
    try:
        parsed = urlsplit(origin)
        host = parsed.hostname
        port = parsed.port
        address = ipaddress.ip_address(host) if host is not None else None
    except ValueError:
        raise ValueError("allowed origins must be loopback HTTP origins") from None
    if (
        parsed.scheme != "http"
        or address is None
        or not address.is_loopback
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("allowed origins must be loopback HTTP origins")

    if address.version == 6:
        authority_host = f"[{address.compressed}]"
    else:
        authority_host = address.compressed
    authority = authority_host if port in (None, 80) else f"{authority_host}:{port}"
    canonical = f"http://{authority}"
    if origin != canonical:
        raise ValueError("allowed origins must use canonical loopback HTTP origin syntax")
    return canonical


def _origin_for_port(port: int) -> str:
    return "http://127.0.0.1" if port == 80 else f"http://127.0.0.1:{port}"


class _MonitorQueryServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    database_path: Path
    allowed_origins: frozenset[str]


class _MonitorQueryHandler(BaseHTTPRequestHandler):
    server: _MonitorQueryServer
    server_version = "GroceryMonitorQueryAPI"
    sys_version = ""

    def do_GET(self) -> None:
        self._dispatch()

    def do_HEAD(self) -> None:
        self._dispatch()

    def do_POST(self) -> None:
        self._dispatch()

    def do_PUT(self) -> None:
        self._dispatch()

    def do_PATCH(self) -> None:
        self._dispatch()

    def do_DELETE(self) -> None:
        self._dispatch()

    def do_OPTIONS(self) -> None:
        self._dispatch()

    def do_TRACE(self) -> None:
        self._dispatch()

    def do_CONNECT(self) -> None:
        self._dispatch()

    def log_message(self, format: str, *args: object) -> None:
        return

    def _request_origin(self) -> tuple[bool, str | None]:
        expected_host = (
            "127.0.0.1"
            if self.server.server_port == 80
            else f"127.0.0.1:{self.server.server_port}"
        )
        hosts = self.headers.get_all("Host", [])
        if len(hosts) != 1 or hosts[0] != expected_host:
            return False, None

        origins = self.headers.get_all("Origin", [])
        if len(origins) > 1:
            return False, None
        if not origins:
            return True, None
        if origins[0] not in self.server.allowed_origins:
            return False, None
        return True, origins[0]

    def _dispatch(self) -> None:
        valid_context, origin = self._request_origin()
        if not valid_context:
            self._send_json(403, {"error": "request_origin_not_allowed"})
            return
        if self.command not in {"GET", "HEAD"}:
            self._send_json(405, {"error": "method_not_allowed"}, origin=origin, allow="GET, HEAD")
            return

        route_status, route = self._parse_route(self.path)
        if route_status is not None:
            self._send_json(route_status, route, origin=origin)
            return

        try:
            if route == ("products", None):
                response = {"products": _list_products(self.server.database_path)}
                self._send_json(200, response, origin=origin)
                return
            _, product_code = route
            history = _product_history(self.server.database_path, product_code)
            if history is None:
                self._send_json(404, {"error": "product_not_found"}, origin=origin)
                return
            self._send_json(
                200,
                {"product_code": product_code, "history": history},
                origin=origin,
            )
        except (OSError, RuntimeError, ValueError, UnicodeError, sqlite3.Error, TypeError):
            self._send_json(503, {"error": "database_unavailable"}, origin=origin)

    @staticmethod
    def _parse_route(path: str) -> tuple[int | None, tuple[str, str | None] | dict[str, str]]:
        if len(path) > 2048:
            return 414, {"error": "path_too_long"}
        if (
            not path.startswith("/")
            or path.startswith("//")
            or "?" in path
            or "#" in path
            or any(ord(character) < 32 or ord(character) == 127 for character in path)
            or _INVALID_PERCENT_ESCAPE.search(path)
        ):
            return 400, {"error": "malformed_path"}
        try:
            decoded_path = unquote(path, encoding="utf-8", errors="strict")
        except UnicodeError:
            return 400, {"error": "malformed_path"}
        if "\\" in decoded_path or "\x00" in decoded_path:
            return 400, {"error": "malformed_path"}

        segments = decoded_path.split("/")
        if segments == ["", "api", "products"]:
            return None, ("products", None)
        if len(segments) == 5 and segments[1:3] == ["api", "products"] and segments[4] == "history":
            product_code = segments[3]
            if not _PRODUCT_CODE.fullmatch(product_code):
                return 400, {"error": "invalid_product_code"}
            return None, ("history", product_code)
        return 404, {"error": "route_not_found"}

    def _send_json(
        self,
        status: int,
        body: dict[str, object],
        *,
        origin: str | None = None,
        allow: str | None = None,
    ) -> None:
        payload = json.dumps(body, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Connection", "close")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if origin is not None:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        if allow is not None:
            self.send_header("Allow", allow)
        self.end_headers()
        self.close_connection = True
        if self.command != "HEAD":
            self.wfile.write(payload)


def create_server(
    database_path: str | Path,
    *,
    port: int = 8765,
    allowed_origins: Sequence[str] | None = None,
) -> _MonitorQueryServer:
    """Create a loopback-only HTTP server for the read-only monitor query API."""
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("port must be an integer between 0 and 65535")
    try:
        normalized_database_path = Path(database_path)
    except (TypeError, ValueError):
        raise ValueError("database_path must be a filesystem path") from None

    if allowed_origins is None:
        configured_origins: frozenset[str] = frozenset()
    else:
        if isinstance(allowed_origins, (str, bytes)):
            raise ValueError("allowed_origins must be a sequence of exact loopback HTTP origins")
        configured_origins = frozenset(_validate_loopback_origin(origin) for origin in allowed_origins)

    server = _MonitorQueryServer(("127.0.0.1", port), _MonitorQueryHandler)
    server.database_path = normalized_database_path
    server.allowed_origins = configured_origins | frozenset({_origin_for_port(server.server_port)})
    return server


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m grocery.monitor_api",
        description="Serve local read-only product and price-history queries from an existing Metro monitor database.",
    )
    parser.add_argument("--db", default=_DEFAULT_DATABASE_PATH, help="existing SQLite monitor database path")
    parser.add_argument("--port", type=int, default=8765, help="loopback HTTP port (default: 8765)")
    parser.add_argument(
        "--allow-origin",
        action="append",
        help="additional exact loopback HTTP origin allowed for browser reads; may be repeated",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        server = create_server(args.db, port=args.port, allowed_origins=args.allow_origin)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    print(f"Product query API listening at http://127.0.0.1:{server.server_port}", file=sys.stderr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

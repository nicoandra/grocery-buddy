from __future__ import annotations

import argparse
import ipaddress
import json
import math
import os
import re
import socket
import socketserver
import sqlite3
import stat
import sys
import threading
from decimal import Decimal, InvalidOperation
from collections.abc import Sequence
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit


_DEFAULT_DATABASE_PATH = ".local/metro-monitor.sqlite3"
_STORE = "metro"
_PRODUCT_CODE = re.compile(r"[0-9]{1,14}\Z")
_INVALID_PERCENT_ESCAPE = re.compile(r"%(?![0-9A-Fa-f]{2})")
_CONTROL_REQUEST = b"shutdown\n"
_CONTROL_ACK = b"ack\n"
_CONTROL_REJECTED = b"error\n"
_CONTROL_SOCKET_MODE = 0o600
_CONTROL_TIMEOUT = 2.0
_EXPLICIT_OFFER_TEXT = re.compile(r"\s*(\d+)\s*/\s*(\d+(?:[.,]\d+)?)\s*\$\s*\Z")
_ALTERNATE_SINGLE_PRICE = re.compile(r"\bou\s+(\d+(?:[.,]\d+)?)\s*\$\s*ch\.", re.IGNORECASE)
_EXPLICIT_UNIT_PRICE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*\$\s*/\s*(?:(\d+(?:[.,]\d+)?)\s*)?(g|kg|ml|l)\b",
    re.IGNORECASE,
)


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


def _finite_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _source_decimal(value: object) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        amount = Decimal(str(value).replace(",", "."))
    except (InvalidOperation, ValueError):
        return None
    return amount if amount.is_finite() and amount >= 0 else None


def _source_minor_units(value: object) -> int | None:
    amount = _source_decimal(value)
    if amount is None:
        return None
    try:
        cents = amount * 100
        if cents != cents.to_integral_value():
            return None
        minor_units = int(cents)
    except (InvalidOperation, OverflowError, ValueError):
        return None
    return minor_units if minor_units <= 9_007_199_254_740_991 else None


def _legacy_price_options(payload: dict[str, object], current_price_minor: object) -> list[dict[str, object]]:
    if (
        type(current_price_minor) is not int
        or current_price_minor < 0
        or _source_minor_units(payload.get("price")) != current_price_minor
    ):
        return []

    offer_quantity: int | None = None
    price_text = payload.get("price_text")
    offer_match = _EXPLICIT_OFFER_TEXT.fullmatch(price_text) if isinstance(price_text, str) else None
    if offer_match:
        try:
            quantity = int(offer_match.group(1))
        except ValueError:
            quantity = 0
        if (
            1 < quantity <= 9_007_199_254_740_991
            and _source_minor_units(offer_match.group(2)) == current_price_minor
        ):
            offer_quantity = quantity

    unit_text = payload.get("unit_price")
    alternate_minor: int | None = None
    unit_matches: list[re.Match[str]] = []
    if isinstance(unit_text, str):
        alternate_match = _ALTERNATE_SINGLE_PRICE.search(unit_text)
        if alternate_match:
            alternate_minor = _source_minor_units(alternate_match.group(1))
        unit_matches = list(_EXPLICIT_UNIT_PRICE.finditer(unit_text))

    explicit_unit_price: float | None = None
    explicit_basis: dict[str, object] | None = None
    if offer_quantity is not None and len(unit_matches) == 1:
        unit_match = unit_matches[0]
        unit_amount = _source_decimal(unit_match.group(1))
        basis_amount = _source_decimal(unit_match.group(2) or "1")
        if unit_amount is not None and basis_amount is not None and basis_amount > 0:
            try:
                parsed_unit_price = float(unit_amount)
                parsed_basis = float(basis_amount)
            except (OverflowError, ValueError):
                parsed_unit_price = parsed_basis = math.inf
            if math.isfinite(parsed_unit_price) and math.isfinite(parsed_basis):
                explicit_unit_price = parsed_unit_price
                basis_quantity: int | float = (
                    int(parsed_basis) if parsed_basis.is_integer() else parsed_basis
                )
                explicit_basis = {"quantity": basis_quantity, "unit": unit_match.group(3).lower()}

    raw_expiry = payload.get("expires_at")
    expires_at = raw_expiry.strip() if isinstance(raw_expiry, str) and raw_expiry.strip() else None
    result: list[dict[str, object]] = []
    if alternate_minor is not None and alternate_minor != current_price_minor:
        result.append({
            "total_price": alternate_minor / 100,
            "min_quantity": 1,
            "unit_price": None,
            "unit_price_basis": None,
            "expires_at": expires_at,
        })
    if offer_quantity is not None:
        result.append({
            "total_price": current_price_minor / 100,
            "min_quantity": offer_quantity,
            "unit_price": explicit_unit_price,
            "unit_price_basis": explicit_basis,
            "expires_at": expires_at,
        })
    return result


def _stored_price_options(
    payload_json: object,
    current_price_minor: object,
) -> list[dict[str, object]]:
    if not isinstance(payload_json, str):
        return []
    try:
        payload = json.loads(payload_json)
    except (json.JSONDecodeError, TypeError):
        return []
    if not isinstance(payload, dict):
        return []
    if not isinstance(payload.get("price_options"), list):
        return _legacy_price_options(payload, current_price_minor)

    result: list[dict[str, object]] = []
    for option in payload["price_options"]:
        if not isinstance(option, dict):
            continue
        total_price = option.get("total_price")
        min_quantity = option.get("min_quantity")
        expires_at = option.get("expires_at")
        if (
            not _finite_number(total_price)
            or total_price < 0
            or type(min_quantity) is not int
            or min_quantity < 1
            or (expires_at is not None and not isinstance(expires_at, str))
        ):
            continue

        unit_price = option.get("unit_price")
        basis = option.get("unit_price_basis")
        normalized_unit_price: float | int | None = None
        normalized_basis: dict[str, object] | None = None
        if (
            _finite_number(unit_price)
            and unit_price >= 0
            and isinstance(basis, dict)
            and _finite_number(basis.get("quantity"))
            and basis["quantity"] > 0
            and isinstance(basis.get("unit"), str)
            and basis["unit"].strip()
        ):
            normalized_unit_price = unit_price
            normalized_basis = {"quantity": basis["quantity"], "unit": basis["unit"].strip()}

        result.append({
            "total_price": total_price,
            "min_quantity": min_quantity,
            "unit_price": normalized_unit_price,
            "unit_price_basis": normalized_basis,
            "expires_at": expires_at,
        })
    return result


def _price_point(
    current_price_minor: object,
    regular_price_minor: object,
    currency: object,
    on_sale: object,
    source: object,
    observed_at: object,
    payload_json: object = None,
) -> dict[str, object]:
    return {
        "current_price_minor": current_price_minor,
        "regular_price_minor": regular_price_minor,
        "currency": currency,
        "on_sale": _sale_flag(on_sale),
        "source": source,
        "observed_at": observed_at,
        "price_options": _stored_price_options(payload_json, current_price_minor),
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
                      latest.observed_at AS latest_observed_at,
                      latest.payload_json AS latest_payload_json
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
                product["latest_payload_json"],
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
            """SELECT price_minor, regular_price_minor, currency, on_sale, source, observed_at, payload_json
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
                row["payload_json"],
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


class _MonitorAPIControlHandler(socketserver.BaseRequestHandler):
    server: _MonitorAPIControlServer

    def handle(self) -> None:
        self.request.settimeout(_CONTROL_TIMEOUT)
        message = bytearray()
        try:
            while len(message) <= len(_CONTROL_REQUEST):
                chunk = self.request.recv(len(_CONTROL_REQUEST) + 1 - len(message))
                if not chunk:
                    break
                message.extend(chunk)
        except (OSError, socket.timeout):
            message.clear()

        if bytes(message) != _CONTROL_REQUEST:
            try:
                self.request.sendall(_CONTROL_REJECTED)
            except OSError:
                pass
            return

        try:
            self.request.sendall(_CONTROL_ACK)
        except OSError:
            return
        self.server.api_server.shutdown()


class _MonitorAPIControlServer(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True
    block_on_close = False

    def __init__(self, api_server: _MonitorQueryServer, socket_path: str | Path) -> None:
        self.api_server = api_server
        self.control_socket_path = Path(socket_path)
        self._socket_identity: tuple[int, int] | None = None
        self.control_socket_path.parent.mkdir(parents=True, exist_ok=True)
        super().__init__(str(self.control_socket_path), _MonitorAPIControlHandler)

    def server_bind(self) -> None:
        previous_umask = os.umask(0o177)
        try:
            super().server_bind()
        finally:
            os.umask(previous_umask)

        socket_info = self.control_socket_path.lstat()
        self._socket_identity = (socket_info.st_dev, socket_info.st_ino)
        if (
            not stat.S_ISSOCK(socket_info.st_mode)
            or socket_info.st_uid != os.getuid()
            or stat.S_IMODE(socket_info.st_mode) != _CONTROL_SOCKET_MODE
        ):
            raise OSError("monitor API control socket must be owned by this user with mode 0600")

    def server_close(self) -> None:
        try:
            super().server_close()
        finally:
            self._unlink_owned_socket()

    def _unlink_owned_socket(self) -> None:
        if self._socket_identity is None:
            return
        try:
            socket_info = self.control_socket_path.lstat()
        except FileNotFoundError:
            return
        if (
            stat.S_ISSOCK(socket_info.st_mode)
            and socket_info.st_uid == os.getuid()
            and (socket_info.st_dev, socket_info.st_ino) == self._socket_identity
        ):
            self.control_socket_path.unlink()


def create_control_server(
    api_server: _MonitorQueryServer,
    socket_path: str | Path,
) -> _MonitorAPIControlServer:
    """Create an owner-only Unix control socket without replacing an existing path."""
    return _MonitorAPIControlServer(api_server, socket_path)


def request_shutdown(socket_path: str | Path) -> bytes:
    """Request graceful shutdown through a private managed-API control socket."""
    path = Path(socket_path)
    try:
        socket_info = path.lstat()
    except FileNotFoundError:
        raise OSError(f"monitor API control socket is absent: {path}") from None
    if (
        not stat.S_ISSOCK(socket_info.st_mode)
        or socket_info.st_uid != os.getuid()
        or stat.S_IMODE(socket_info.st_mode) != _CONTROL_SOCKET_MODE
    ):
        raise OSError(f"monitor API control socket is not a private socket owned by this user: {path}")

    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(_CONTROL_TIMEOUT)
            connection.connect(str(path))
            connection.sendall(_CONTROL_REQUEST)
            connection.shutdown(socket.SHUT_WR)
            response = bytearray()
            while len(response) <= len(_CONTROL_ACK):
                chunk = connection.recv(len(_CONTROL_ACK) + 1 - len(response))
                if not chunk:
                    break
                response.extend(chunk)
    except OSError as error:
        raise OSError(f"cannot reach monitor API control socket {path}: {error}") from None

    if bytes(response) != _CONTROL_ACK:
        raise OSError(f"monitor API control socket rejected the shutdown request: {path}")
    return bytes(response)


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
    parser.add_argument(
        "--control-socket",
        help="optional owner-only Unix socket for the managed graceful-shutdown request",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    server: _MonitorQueryServer | None = None
    control_server: _MonitorAPIControlServer | None = None
    try:
        server = create_server(args.db, port=args.port, allowed_origins=args.allow_origin)
        if args.control_socket is not None:
            control_server = create_control_server(server, args.control_socket)
    except (OSError, ValueError) as error:
        if control_server is not None:
            control_server.server_close()
        if server is not None:
            server.server_close()
        print(f"error: {error}", file=sys.stderr)
        return 2

    assert server is not None
    control_thread = None
    try:
        if control_server is not None:
            control_thread = threading.Thread(target=control_server.serve_forever, daemon=True)
            control_thread.start()
        print(f"Product query API listening at http://127.0.0.1:{server.server_port}", file=sys.stderr)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            if control_server is not None:
                if control_thread is not None and control_thread.is_alive():
                    control_server.shutdown()
                    control_thread.join(timeout=2)
                control_server.server_close()
        finally:
            server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from decimal import Decimal, InvalidOperation
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Sequence
from urllib.parse import unquote_to_bytes, urlsplit

from grocery.models import (
    LocalOfferBatch,
    LocalOfferInput,
    ReadyAlert,
    RuleMatch,
    WishlistEvaluation,
    WishlistItem,
    WishlistRule,
)
from grocery.simulated_cart import (
    ReadinessSnapshotChangedError,
    SimulatedCartItemConflictError,
    SQLiteSimulatedCartStore,
    WishlistItemChangedError,
)
from grocery.storage import SQLiteMonitorStore
from grocery.wishlist import SQLiteWishlistStore
from grocery.wishlist_rules import WishlistRuleService


_DEFAULT_DATABASE_PATH = ".local/metro-monitor.sqlite3"
_DEFAULT_PORT = 8766
_ALLOWED_ORIGIN = "http://127.0.0.1:5173"
_MAX_REQUEST_BODY = 64 * 1024
_INVALID_PERCENT_ESCAPE = re.compile(r"%(?![0-9A-Fa-f]{2})")
_CURRENCY = re.compile(r"[A-Z]{3}\Z")


class _APIError(Exception):
    def __init__(self, status: int, code: str, *, allow: str | None = None) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.allow = allow


class _WishlistAPIServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, database_path: Path, port: int) -> None:
        self.database_path = database_path
        self.wishlist_store = SQLiteWishlistStore(database_path)
        self.monitor_store = SQLiteMonitorStore(database_path)
        self.simulated_cart_store = SQLiteSimulatedCartStore(database_path)
        self.rule_service = WishlistRuleService(self.wishlist_store)
        super().__init__(("127.0.0.1", port), _WishlistAPIHandler)


class _WishlistAPIHandler(BaseHTTPRequestHandler):
    server: _WishlistAPIServer
    server_version = "GroceryWishlistAPI"
    sys_version = ""
    _cors_origin: str | None = None

    def do_GET(self) -> None:
        self._dispatch()

    def do_PUT(self) -> None:
        self._dispatch()

    def do_POST(self) -> None:
        self._dispatch()

    def do_DELETE(self) -> None:
        self._dispatch()

    def do_OPTIONS(self) -> None:
        self._dispatch()

    def do_HEAD(self) -> None:
        self._dispatch()

    def do_PATCH(self) -> None:
        self._dispatch()

    def log_message(self, format: str, *args: object) -> None:
        return

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        if code == 501:
            self._cors_origin = None
            try:
                self._validate_host_and_origin()
            except _APIError as error:
                self._send_json(error.status, {"error": error.code})
            else:
                self._send_json(405, {"error": "method_not_allowed"})
            return
        self._send_json(code, {"error": "invalid_request"})

    def _dispatch(self) -> None:
        self._cors_origin: str | None = None
        try:
            self._validate_host_and_origin()
            segments = self._path_segments()
            if self.command == "OPTIONS":
                self._handle_preflight(segments)
                return

            if segments == ("api", "wishlist"):
                if self.command == "GET":
                    self._ensure_no_body()
                    self._send_json(200, self._wishlist_listing())
                    return
                if self.command == "PUT":
                    item = self._parse_item(self._read_json_object())
                    saved = self.server.wishlist_store.add_or_update_item(
                        item.store,
                        item.product_code,
                        item.desired_quantity,
                        mode=item.mode,
                        rules=item.rules,
                    )
                    self._send_json(200, {"item": saved.to_dict()})
                    return
                self._method_not_allowed("GET, PUT, OPTIONS")
                return

            if segments == ("api", "simulated-cart"):
                if self.command != "GET":
                    self._method_not_allowed("GET, OPTIONS")
                    return
                self._ensure_no_body()
                self._send_json(200, {
                    "items": [item.to_dict() for item in self.server.simulated_cart_store.list_items()],
                })
                return

            if segments == ("api", "wishlist", "alerts"):
                if self.command != "GET":
                    self._method_not_allowed("GET, OPTIONS")
                    return
                self._ensure_no_body()
                self._send_json(200, self._alerts_listing())
                return

            if len(segments) == 4 and segments[:2] == ("api", "wishlist"):
                store, product_code = segments[2:]
                if self.command != "DELETE":
                    self._method_not_allowed("DELETE, OPTIONS")
                    return
                self._ensure_no_body()
                if not self.server.wishlist_store.remove_item(store, product_code):
                    raise _APIError(404, "wishlist_item_not_found")
                self._send_json(200, {"removed": True})
                return

            if (
                len(segments) == 5
                and segments[:2] == ("api", "wishlist")
                and segments[4] == "rules"
            ):
                store, product_code = segments[2:4]
                if self.command != "GET":
                    self._method_not_allowed("GET, OPTIONS")
                    return
                self._ensure_no_body()
                rules = self.server.wishlist_store.latest_rule_set(store, product_code)
                self._send_json(200, {
                    "rules": None if rules is None else [rule.to_dict() for rule in rules],
                })
                return

            if (
                len(segments) == 5
                and segments[:2] == ("api", "wishlist")
                and segments[4] == "offers"
            ):
                store, product_code = segments[2:4]
                if self.command != "POST":
                    self._method_not_allowed("POST, OPTIONS")
                    return
                batch = self._save_offer_batch(store, product_code, self._read_json_object())
                self._send_json(201, {
                    "batch": {
                        "batch_id": batch.batch_id,
                        "observation_id": batch.observation_id,
                    },
                })
                return

            if (
                len(segments) == 5
                and segments[:2] == ("api", "wishlist")
                and segments[4] == "simulated-cart"
            ):
                store, product_code = segments[2:4]
                if self.command != "POST":
                    self._method_not_allowed("POST, OPTIONS")
                    return
                self._move_to_simulated_cart(
                    store, product_code, self._read_optional_json_object()
                )
                return

            self._not_found()
        except _APIError as error:
            headers = {"Allow": error.allow} if error.allow is not None else None
            self._send_json(error.status, {"error": error.code}, extra_headers=headers)
        except (ValueError, TypeError, InvalidOperation):
            self._send_json(400, {"error": "invalid_request"})
        except (OSError, sqlite3.Error):
            self._send_json(503, {"error": "database_unavailable"})

    def _handle_preflight(self, segments: tuple[str, ...]) -> None:
        self._ensure_no_body()
        methods = self._route_methods(segments)
        if methods is None:
            self._not_found()
            return
        if self._cors_origin != _ALLOWED_ORIGIN:
            raise _APIError(403, "origin_not_allowed")
        requested_methods = self.headers.get_all("Access-Control-Request-Method", [])
        if len(requested_methods) != 1:
            raise _APIError(400, "invalid_preflight")
        if requested_methods[0] not in methods:
            raise _APIError(403, "preflight_not_allowed")
        requested_header_values = self.headers.get_all("Access-Control-Request-Headers", [])
        if len(requested_header_values) > 1:
            raise _APIError(403, "preflight_not_allowed")
        if requested_header_values:
            requested_headers = [
                header.strip().lower()
                for header in requested_header_values[0].split(",")
            ]
            if not requested_headers or any(
                header != "content-type" for header in requested_headers
            ):
                raise _APIError(403, "preflight_not_allowed")
        self._send_no_content(204, {
            "Access-Control-Allow-Methods": ", ".join(sorted(methods)),
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Max-Age": "600",
        })

    @staticmethod
    def _route_methods(segments: tuple[str, ...]) -> set[str] | None:
        if segments == ("api", "wishlist"):
            return {"GET", "PUT"}
        if segments == ("api", "simulated-cart"):
            return {"GET"}
        if segments == ("api", "wishlist", "alerts"):
            return {"GET"}
        if len(segments) == 4 and segments[:2] == ("api", "wishlist"):
            return {"DELETE"}
        if (
            len(segments) == 5
            and segments[:2] == ("api", "wishlist")
            and segments[4] == "rules"
        ):
            return {"GET"}
        if (
            len(segments) == 5
            and segments[:2] == ("api", "wishlist")
            and segments[4] == "offers"
        ):
            return {"POST"}
        if (
            len(segments) == 5
            and segments[:2] == ("api", "wishlist")
            and segments[4] == "simulated-cart"
        ):
            return {"POST"}
        return None

    def _read_optional_json_object(self) -> dict[str, object]:
        lengths = self.headers.get_all("Content-Length", [])
        transfer_encodings = self.headers.get_all("Transfer-Encoding", [])
        content_types = self.headers.get_all("Content-Type", [])
        if not lengths and not transfer_encodings and not content_types:
            return {}
        if (
            len(lengths) == 1
            and not transfer_encodings
            and lengths[0].isascii()
            and lengths[0].isdigit()
            and int(lengths[0]) == 0
        ):
            self._ensure_no_body()
            return {}
        return self._read_json_object()

    def _move_to_simulated_cart(
        self,
        store: str,
        product_code: str,
        payload: dict[str, object],
    ) -> None:
        if set(payload) - {"effective_quantity"}:
            raise _APIError(400, "invalid_request")
        requested_quantity = payload.get("effective_quantity")
        if "effective_quantity" in payload and (
            type(requested_quantity) is not int or requested_quantity < 1
        ):
            raise _APIError(400, "invalid_request")

        item = self.server.wishlist_store.get_item(store, product_code)
        if item is None:
            existing = self.server.simulated_cart_store.get_item(store, product_code)
            if existing is None:
                raise _APIError(404, "wishlist_item_not_found")
            if requested_quantity is not None and requested_quantity != existing.effective_quantity:
                raise _APIError(409, "simulated_cart_item_exists")
            self._send_json(200, {"item": existing.to_dict()})
            return

        evaluation = self.server.rule_service.evaluate_item(
            store, product_code, persist_alerts=False
        )
        if not evaluation.ready:
            raise _APIError(409, "wishlist_item_not_ready")
        eligible_quantities = self._eligible_effective_quantities(item, evaluation)
        if requested_quantity is None and len(eligible_quantities) > 1:
            self._send_json(409, {
                "error": "quantity_choice_required",
                "eligible_quantities": eligible_quantities,
            })
            return
        if requested_quantity is None:
            effective_quantity = eligible_quantities[0]
        elif requested_quantity not in eligible_quantities:
            raise _APIError(400, "invalid_quantity_choice")
        else:
            effective_quantity = requested_quantity

        try:
            moved = self.server.simulated_cart_store.move_item(
                item,
                effective_quantity=effective_quantity,
                readiness_snapshot=evaluation.readiness_snapshot,
            )
        except ReadinessSnapshotChangedError:
            raise _APIError(409, "readiness_changed") from None
        except SimulatedCartItemConflictError:
            raise _APIError(409, "simulated_cart_item_exists") from None
        except WishlistItemChangedError:
            raise _APIError(409, "wishlist_item_changed") from None
        self._send_json(200, {"item": moved.to_dict()})

    @staticmethod
    def _eligible_effective_quantities(
        item: WishlistItem,
        evaluation: WishlistEvaluation,
    ) -> list[int]:
        quantities: set[int] = set()
        for match in evaluation.matching_rules:
            if match.rule.method not in {"target_total", "savings"}:
                continue
            offers = match.details.get("offers")
            if not isinstance(offers, list):
                continue
            for offer in offers:
                if not isinstance(offer, dict):
                    continue
                minimum_quantity = offer.get("minimum_quantity")
                if type(minimum_quantity) is not int or minimum_quantity < 1:
                    continue
                quantities.add(
                    minimum_quantity
                    * ((item.desired_quantity + minimum_quantity - 1) // minimum_quantity)
                )
        return sorted(quantities) if quantities else [item.desired_quantity]

    def _save_offer_batch(
        self,
        store: str,
        product_code: str,
        payload: dict[str, object],
    ) -> LocalOfferBatch:
        if set(payload) != {"observation_id", "offers"}:
            raise _APIError(400, "invalid_request")
        observation_id = payload["observation_id"]
        offers_value = payload["offers"]
        if type(observation_id) is not int or observation_id < 1:
            raise _APIError(400, "invalid_request")
        if not isinstance(offers_value, list) or not offers_value:
            raise _APIError(400, "invalid_request")
        offers = tuple(self._parse_offer(value) for value in offers_value)
        item = self.server.wishlist_store.get_item(store, product_code)
        if item is None:
            raise _APIError(404, "wishlist_item_not_found")
        for offer in offers:
            intended_quantity = offer.minimum_quantity * (
                (item.desired_quantity + offer.minimum_quantity - 1)
                // offer.minimum_quantity
            )
            if offer.offer_total_quantity != intended_quantity:
                raise _APIError(400, "invalid_request")
        observations = self.server.monitor_store.price_history(product_code, store=store)
        if not any(observation["id"] == observation_id for observation in observations):
            raise _APIError(400, "invalid_observation")
        return self.server.wishlist_store.save_offer_batch(
            store,
            product_code,
            observation_id,
            offers,
        )

    @staticmethod
    def _parse_offer(value: object) -> LocalOfferInput:
        required = {
            "minimum_quantity",
            "offer_total_quantity",
            "offer_total_minor",
            "single_unit_baseline_minor",
            "currency",
        }
        if not isinstance(value, dict) or set(value) != required:
            raise _APIError(400, "invalid_request")
        minimum_quantity = value["minimum_quantity"]
        offer_total_quantity = value["offer_total_quantity"]
        offer_total_minor = value["offer_total_minor"]
        baseline_minor = value["single_unit_baseline_minor"]
        currency = value["currency"]
        if (
            type(minimum_quantity) is not int
            or minimum_quantity < 1
            or type(offer_total_quantity) is not int
            or offer_total_quantity < 1
            or type(offer_total_minor) is not int
            or offer_total_minor < 0
            or type(baseline_minor) is not int
            or baseline_minor < 0
            or not isinstance(currency, str)
            or _CURRENCY.fullmatch(currency) is None
        ):
            raise _APIError(400, "invalid_request")
        return LocalOfferInput(
            minimum_quantity=minimum_quantity,
            offer_total_quantity=offer_total_quantity,
            offer_total_minor=offer_total_minor,
            single_unit_baseline_minor=baseline_minor,
            currency=currency,
        )

    def _alerts_listing(self) -> dict[str, object]:
        """Evaluate active items, then list the idempotently persisted alert history."""
        self.server.rule_service.evaluate_all()
        alerts: list[ReadyAlert] = []
        for product in self.server.monitor_store.list_monitored_products():
            alerts.extend(self.server.rule_service.list_alerts(
                product["store"], product["product_code"]
            ))
        return {"alerts": [self._ready_alert(alert) for alert in alerts]}

    def _validate_host_and_origin(self) -> None:
        expected_host = (
            "127.0.0.1"
            if self.server.server_port == 80
            else f"127.0.0.1:{self.server.server_port}"
        )
        hosts = self.headers.get_all("Host", [])
        if len(hosts) != 1 or hosts[0] != expected_host:
            raise _APIError(403, "invalid_host")

        origins = self.headers.get_all("Origin", [])
        if len(origins) > 1 or (origins and origins[0] != _ALLOWED_ORIGIN):
            raise _APIError(403, "origin_not_allowed")
        self._cors_origin = origins[0] if origins else None

    def _path_segments(self) -> tuple[str, ...]:
        try:
            parsed = urlsplit(self.path)
        except ValueError:
            raise _APIError(400, "invalid_path") from None
        if (
            not self.path.startswith("/")
            or parsed.scheme
            or parsed.netloc
            or "?" in self.path
            or "#" in self.path
            or parsed.query
            or parsed.fragment
            or not parsed.path.startswith("/")
        ):
            raise _APIError(400, "invalid_path")
        if _INVALID_PERCENT_ESCAPE.search(parsed.path):
            raise _APIError(400, "invalid_path")
        try:
            segments = tuple(
                unquote_to_bytes(segment).decode("utf-8")
                for segment in parsed.path.split("/")[1:]
            )
        except UnicodeDecodeError:
            raise _APIError(400, "invalid_path") from None
        if any(
            not segment
            or any(ord(character) < 32 or ord(character) == 127 for character in segment)
            for segment in segments
        ):
            raise _APIError(400, "invalid_path")
        return segments

    def _ensure_no_body(self) -> None:
        if self.headers.get_all("Transfer-Encoding", []):
            raise _APIError(400, "invalid_request_body")
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) > 1:
            raise _APIError(400, "invalid_content_length")
        if lengths:
            value = lengths[0]
            if not value.isascii() or not value.isdigit():
                raise _APIError(400, "invalid_content_length")
            if int(value) != 0:
                raise _APIError(400, "unexpected_request_body")

    def _read_json_object(self) -> dict[str, object]:
        content_types = self.headers.get_all("Content-Type", [])
        if len(content_types) != 1:
            raise _APIError(415, "unsupported_media_type")
        content_type_parts = [part.strip() for part in content_types[0].split(";")]
        if content_type_parts[0].lower() != "application/json":
            raise _APIError(415, "unsupported_media_type")
        if any(
            part.lower() != "charset=utf-8"
            for part in content_type_parts[1:]
        ):
            raise _APIError(415, "unsupported_media_type")

        if self.headers.get_all("Transfer-Encoding", []):
            raise _APIError(400, "invalid_request_body")
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1:
            raise _APIError(411, "content_length_required")
        length_text = lengths[0]
        if not length_text.isascii() or not length_text.isdigit():
            raise _APIError(400, "invalid_content_length")
        length = int(length_text)
        if length > _MAX_REQUEST_BODY:
            raise _APIError(413, "request_body_too_large")
        raw_body = self.rfile.read(length)

        def unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
            result: dict[str, object] = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("duplicate JSON key")
                result[key] = value
            return result

        def reject_constant(value: str) -> None:
            raise ValueError(f"invalid JSON constant: {value}")

        try:
            text = raw_body.decode("utf-8")
            value = json.loads(
                text,
                object_pairs_hook=unique_pairs,
                parse_constant=reject_constant,
            )
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError):
            raise _APIError(400, "invalid_json") from None
        if not isinstance(value, dict):
            raise _APIError(400, "invalid_json")
        return value

    def _parse_item(self, payload: dict[str, object]) -> WishlistItem:
        required = {"store", "product_code", "desired_quantity", "mode", "rules"}
        if set(payload) != required:
            raise _APIError(400, "invalid_request")
        store = payload["store"]
        product_code = payload["product_code"]
        quantity = payload["desired_quantity"]
        mode = payload["mode"]
        if (
            not self._valid_identity_text(store)
            or not self._valid_identity_text(product_code)
            or type(quantity) is not int
            or quantity < 1
            or not isinstance(mode, str)
            or mode not in {"add_now", "when_convenient"}
            or not isinstance(payload["rules"], list)
        ):
            raise _APIError(400, "invalid_request")
        rules = tuple(self._parse_rule(value) for value in payload["rules"])
        return WishlistItem(
            store=store,
            product_code=product_code,
            desired_quantity=quantity,
            mode=mode,
            rules=rules,
        )

    @staticmethod
    def _valid_identity_text(value: object) -> bool:
        return (
            isinstance(value, str)
            and bool(value.strip())
            and not any(ord(character) < 32 or ord(character) == 127 for character in value)
        )

    @staticmethod
    def _parse_rule(value: object) -> WishlistRule:
        if not isinstance(value, dict):
            raise _APIError(400, "invalid_request")
        allowed = {"method", "threshold_minor", "currency", "threshold_percent", "enabled"}
        if set(value) - allowed or "method" not in value:
            raise _APIError(400, "invalid_request")
        method = value["method"]
        threshold_minor = value.get("threshold_minor")
        currency = value.get("currency")
        threshold_percent = value.get("threshold_percent")
        enabled = value.get("enabled", True)
        if (
            not isinstance(method, str)
            or (threshold_minor is not None and type(threshold_minor) is not int)
            or (currency is not None and not isinstance(currency, str))
            or (threshold_percent is not None and not isinstance(threshold_percent, str))
            or type(enabled) is not bool
        ):
            raise _APIError(400, "invalid_request")
        try:
            decimal_percent = (
                None if threshold_percent is None else Decimal(threshold_percent)
            )
        except InvalidOperation:
            raise _APIError(400, "invalid_request") from None
        return WishlistRule(
            method=method,
            threshold_minor=threshold_minor,
            currency=currency,
            threshold_percent=decimal_percent,
            enabled=enabled,
        )

    def _wishlist_listing(self) -> dict[str, object]:
        """Return current readiness; WishlistRuleService persists newly matched alerts."""
        items = self.server.wishlist_store.list_items()
        return {"items": [self._wishlist_item(item) for item in items]}

    def _wishlist_item(self, item: WishlistItem) -> dict[str, object]:
        """Mark only batches linked to the newest stored observation as current."""
        history = self.server.monitor_store.price_history(
            item.product_code, store=item.store
        )
        current = max(history, key=lambda observation: observation["id"]) if history else None
        evaluation = self.server.rule_service.evaluate_item(
            item.store, item.product_code
        )
        batches = self.server.wishlist_store.list_offer_batches(
            item.store, item.product_code
        )
        current_observation_id = None if current is None else current["id"]
        current_batch = next(
            (batch for batch in batches if batch.observation_id == current_observation_id),
            None,
        )
        return {
            **item.to_dict(),
            "current_observation_id": current_observation_id,
            "current_offer_batch_id": None if current_batch is None else current_batch.batch_id,
            "offer_batches": [
                {
                    "batch_id": batch.batch_id,
                    "store": batch.store,
                    "product_code": batch.product_code,
                    "observation_id": batch.observation_id,
                    "recorded_at": batch.recorded_at,
                    "is_current": batch.observation_id == current_observation_id,
                    "offers": [
                        {
                            "position": offer.position,
                            "minimum_quantity": offer.minimum_quantity,
                            "intended_quantity": offer.intended_quantity,
                            "offer_total_quantity": offer.offer_total_quantity,
                            "offer_total_minor": offer.offer_total_minor,
                            "single_unit_baseline_minor": offer.single_unit_baseline_minor,
                            "currency": offer.currency,
                        }
                        for offer in batch.offers
                    ],
                }
                for batch in batches
            ],
            "readiness": {
                "ready": evaluation.ready,
                "matching_rules": [self._rule_match(match) for match in evaluation.matching_rules],
                "new_alerts": [self._ready_alert(alert) for alert in evaluation.new_alerts],
            },
        }

    @staticmethod
    def _rule_match(match: RuleMatch) -> dict[str, object]:
        return {
            "rule": match.rule.to_dict(),
            "rule_key": match.rule_key,
            "observation_id": match.observation_id,
            "observed_at": match.observed_at,
            "details": match.details,
        }

    @staticmethod
    def _ready_alert(alert: ReadyAlert) -> dict[str, object]:
        return {
            "alert_id": alert.alert_id,
            "store": alert.store,
            "product_code": alert.product_code,
            "rule": alert.rule.to_dict(),
            "rule_key": alert.rule_key,
            "observation_id": alert.observation_id,
            "observed_at": alert.observed_at,
            "details": alert.details,
        }

    def _method_not_allowed(self, allow: str) -> None:
        self._send_json(
            405,
            {"error": "method_not_allowed"},
            extra_headers={"Allow": allow},
        )

    def _not_found(self) -> None:
        self._send_json(404, {"error": "not_found"})

    def _send_no_content(self, status: int, extra_headers: dict[str, str]) -> None:
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.send_header("Vary", "Origin")
        if self._cors_origin is not None:
            self.send_header("Access-Control-Allow-Origin", self._cors_origin)
        for name, value in extra_headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.close_connection = True

    def _send_json(
        self,
        status: int,
        payload: dict[str, object],
        *,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.send_header("Vary", "Origin")
        if self._cors_origin is not None:
            self.send_header("Access-Control-Allow-Origin", self._cors_origin)
        if extra_headers:
            for name, value in extra_headers.items():
                self.send_header(name, value)
        self.end_headers()
        self.close_connection = True
        if self.command != "HEAD":
            self.wfile.write(body)


def create_server(
    database_path: str | Path,
    *,
    port: int = _DEFAULT_PORT,
) -> _WishlistAPIServer:
    """Create the separate local wishlist and simulated-cart API on loopback."""
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("port must be an integer between 0 and 65535")
    try:
        normalized_database_path = Path(database_path)
    except (TypeError, ValueError):
        raise ValueError("database_path must be a filesystem path") from None
    return _WishlistAPIServer(normalized_database_path, port)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m grocery.wishlist_api",
        description=(
            "Serve local wishlist, offer, and simulated-cart data at 127.0.0.1:8766. "
            f"Browser requests are limited to the exact origin {_ALLOWED_ORIGIN}."
        ),
    )
    parser.add_argument("--db", default=_DEFAULT_DATABASE_PATH, help="local SQLite database path")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    server = create_server(args.db)
    try:
        print(f"Serving local wishlist/simulated-cart API at http://127.0.0.1:{server.server_port}")
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

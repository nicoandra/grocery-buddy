from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from grocery.models import (
    LocalOfferBatch,
    LocalOfferDetail,
    LocalOfferInput,
    ReadyAlert,
    WishlistItem,
    WishlistRule,
)


_MAX_MINOR = 2**63 - 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS wishlist_item (
    store TEXT NOT NULL,
    product_code TEXT NOT NULL,
    desired_quantity INTEGER NOT NULL CHECK (desired_quantity >= 1),
    mode TEXT NOT NULL DEFAULT 'add_now' CHECK (mode IN ('add_now', 'when_convenient')),
    rules_json TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(rules_json)),
    PRIMARY KEY (store, product_code)
);

CREATE TABLE IF NOT EXISTS wishlist_rule_default (
    store TEXT NOT NULL,
    product_code TEXT NOT NULL,
    rules_json TEXT NOT NULL CHECK (json_valid(rules_json)),
    PRIMARY KEY (store, product_code)
);

CREATE TABLE IF NOT EXISTS wishlist_offer_batch (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    store TEXT NOT NULL,
    product_code TEXT NOT NULL,
    observation_id INTEGER NOT NULL UNIQUE,
    recorded_at TEXT NOT NULL,
    FOREIGN KEY (observation_id) REFERENCES price_observation(id)
);

CREATE TABLE IF NOT EXISTS wishlist_offer_detail (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL,
    position INTEGER NOT NULL CHECK (position >= 0),
    minimum_quantity INTEGER NOT NULL CHECK (minimum_quantity >= 1),
    intended_quantity INTEGER NOT NULL CHECK (intended_quantity >= 1),
    offer_total_quantity INTEGER NOT NULL CHECK (offer_total_quantity >= 1),
    offer_total_minor INTEGER NOT NULL CHECK (offer_total_minor >= 0),
    single_unit_baseline_minor INTEGER NOT NULL CHECK (single_unit_baseline_minor >= 0),
    currency TEXT NOT NULL,
    UNIQUE (batch_id, position),
    FOREIGN KEY (batch_id) REFERENCES wishlist_offer_batch(id)
);

CREATE TABLE IF NOT EXISTS wishlist_ready_alert (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    store TEXT NOT NULL,
    product_code TEXT NOT NULL,
    rule_key TEXT NOT NULL,
    rule_json TEXT NOT NULL CHECK (json_valid(rule_json)),
    observation_id INTEGER NOT NULL,
    observed_at TEXT NOT NULL,
    details_json TEXT NOT NULL CHECK (json_valid(details_json)),
    UNIQUE (store, product_code, rule_key, observation_id),
    FOREIGN KEY (observation_id) REFERENCES price_observation(id)
);
"""


class SQLiteWishlistStore:
    """Persist explicit local wishlist changes independently of monitor state."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.executescript(_SCHEMA)
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(wishlist_item)")
            }
            if "mode" not in columns:
                connection.execute(
                    """ALTER TABLE wishlist_item ADD COLUMN mode TEXT NOT NULL
                       DEFAULT 'add_now' CHECK (mode IN ('add_now', 'when_convenient'))"""
                )
            if "rules_json" not in columns:
                connection.execute(
                    """ALTER TABLE wishlist_item ADD COLUMN rules_json TEXT NOT NULL
                       DEFAULT '[]' CHECK (json_valid(rules_json))"""
                )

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

    def add_or_update_item(
        self,
        store: str,
        product_code: str,
        desired_quantity: int,
        *,
        mode: str = "add_now",
        rules: Sequence[WishlistRule] = (),
    ) -> WishlistItem:
        item = self._validated_item(store, product_code, desired_quantity, mode, rules)
        rules_json = self._encode_rules(item.rules)
        with self._connection() as connection:
            self._write_item(connection, item, rules_json)
            if item.mode == "when_convenient":
                connection.execute(
                    """INSERT INTO wishlist_rule_default (store, product_code, rules_json)
                       VALUES (?, ?, ?)
                       ON CONFLICT (store, product_code) DO UPDATE SET
                         rules_json = excluded.rules_json""",
                    (item.store, item.product_code, rules_json),
                )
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
                """SELECT store, product_code, desired_quantity, mode, rules_json
                   FROM wishlist_item ORDER BY store, product_code"""
            ).fetchall()
        return [
            WishlistItem(
                store=row["store"],
                product_code=row["product_code"],
                desired_quantity=row["desired_quantity"],
                mode=row["mode"],
                rules=self._decode_rules(row["rules_json"]),
            )
            for row in rows
        ]

    def latest_rule_set(self, store: str, product_code: str) -> tuple[WishlistRule, ...] | None:
        self._validate_identity(store, product_code)
        with self._connection() as connection:
            row = connection.execute(
                """SELECT rules_json FROM wishlist_rule_default
                   WHERE store = ? AND product_code = ?""",
                (store, product_code),
            ).fetchone()
        return None if row is None else self._decode_rules(row["rules_json"])

    def get_item(self, store: str, product_code: str) -> WishlistItem | None:
        self._validate_identity(store, product_code)
        with self._connection() as connection:
            row = connection.execute(
                """SELECT store, product_code, desired_quantity, mode, rules_json
                   FROM wishlist_item WHERE store = ? AND product_code = ?""",
                (store, product_code),
            ).fetchone()
        if row is None:
            return None
        return WishlistItem(
            store=row["store"],
            product_code=row["product_code"],
            desired_quantity=row["desired_quantity"],
            mode=row["mode"],
            rules=self._decode_rules(row["rules_json"]),
        )

    def save_offer_batch(
        self,
        store: str,
        product_code: str,
        observation_id: int,
        offers: Sequence[LocalOfferInput],
        *,
        recorded_at: datetime | None = None,
    ) -> LocalOfferBatch:
        self._validate_identity(store, product_code)
        if type(observation_id) is not int or observation_id < 1:
            raise ValueError("observation_id must be a positive integer")
        item = self.get_item(store, product_code)
        if item is None:
            raise ValueError("offer details require an existing wishlist item")
        timestamp = self._timestamp(recorded_at)
        if (
            not isinstance(offers, Sequence)
            or isinstance(offers, (str, bytes))
            or not offers
        ):
            raise ValueError("offers must be a non-empty sequence of LocalOfferInput values")

        prepared: list[LocalOfferDetail] = []
        for position, offer in enumerate(offers):
            if not isinstance(offer, LocalOfferInput):
                raise ValueError("each offer must be a LocalOfferInput")
            if (
                type(offer.minimum_quantity) is not int
                or not 1 <= offer.minimum_quantity <= _MAX_MINOR
            ):
                raise ValueError("minimum_quantity must be a positive integer")
            if (
                type(offer.offer_total_quantity) is not int
                or not 1 <= offer.offer_total_quantity <= _MAX_MINOR
            ):
                raise ValueError("offer_total_quantity must be a positive integer")
            if (
                type(offer.offer_total_minor) is not int
                or not 0 <= offer.offer_total_minor <= _MAX_MINOR
            ):
                raise ValueError("offer_total_minor must be a non-negative integer amount")
            if (
                type(offer.single_unit_baseline_minor) is not int
                or not 0 <= offer.single_unit_baseline_minor <= _MAX_MINOR
            ):
                raise ValueError("single_unit_baseline_minor must be a non-negative integer amount")
            if not self._valid_currency(offer.currency):
                raise ValueError("currency must be a three-letter uppercase code")
            intended_quantity = offer.minimum_quantity * (
                (item.desired_quantity + offer.minimum_quantity - 1) // offer.minimum_quantity
            )
            if intended_quantity > _MAX_MINOR:
                raise ValueError("derived intended quantity is too large")
            prepared.append(LocalOfferDetail(
                position=position,
                minimum_quantity=offer.minimum_quantity,
                intended_quantity=intended_quantity,
                offer_total_quantity=offer.offer_total_quantity,
                offer_total_minor=offer.offer_total_minor,
                single_unit_baseline_minor=offer.single_unit_baseline_minor,
                currency=offer.currency,
            ))

        with self._connection() as connection:
            try:
                observation = connection.execute(
                    """SELECT store, product_code, observed_at FROM price_observation
                       WHERE id = ?""",
                    (observation_id,),
                ).fetchone()
            except sqlite3.OperationalError as error:
                raise ValueError("monitor observation does not exist") from error
            if (
                observation is None
                or observation["store"] != store
                or observation["product_code"] != product_code
            ):
                raise ValueError("observation identity must exactly match store and product_code")
            self._parse_timestamp(observation["observed_at"], "monitor observation timestamp")
            exists = connection.execute(
                "SELECT 1 FROM wishlist_offer_batch WHERE observation_id = ?",
                (observation_id,),
            ).fetchone()
            if exists is not None:
                raise ValueError("an offer batch already exists for this observation")
            cursor = connection.execute(
                """INSERT INTO wishlist_offer_batch (
                       store, product_code, observation_id, recorded_at
                   ) VALUES (?, ?, ?, ?)""",
                (store, product_code, observation_id, timestamp),
            )
            batch_id = cursor.lastrowid
            connection.executemany(
                """INSERT INTO wishlist_offer_detail (
                       batch_id, position, minimum_quantity, intended_quantity,
                       offer_total_quantity, offer_total_minor, single_unit_baseline_minor, currency
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        batch_id,
                        offer.position,
                        offer.minimum_quantity,
                        offer.intended_quantity,
                        offer.offer_total_quantity,
                        offer.offer_total_minor,
                        offer.single_unit_baseline_minor,
                        offer.currency,
                    )
                    for offer in prepared
                ],
            )
        return LocalOfferBatch(
            batch_id=batch_id,
            store=store,
            product_code=product_code,
            observation_id=observation_id,
            recorded_at=timestamp,
            offers=tuple(prepared),
        )

    def record_ready_alerts(self, alerts: Sequence[ReadyAlert]) -> list[ReadyAlert]:
        if not isinstance(alerts, Sequence) or isinstance(alerts, (str, bytes)):
            raise ValueError("alerts must be a sequence of ReadyAlert values")
        prepared: list[tuple[ReadyAlert, str, str]] = []
        for alert in alerts:
            if not isinstance(alert, ReadyAlert) or alert.alert_id is not None:
                raise ValueError("new alerts must be unpersisted ReadyAlert values")
            if not isinstance(alert.details, dict):
                raise ValueError("alert details must be a dictionary")
            self._validate_identity(alert.store, alert.product_code)
            self._validate_rule(alert.rule)
            if not isinstance(alert.rule_key, str) or not alert.rule_key:
                raise ValueError("rule_key must be a non-empty string")
            if type(alert.observation_id) is not int or alert.observation_id < 1:
                raise ValueError("observation_id must be a positive integer")
            observed_at = self._timestamp_from_string(alert.observed_at, "observed_at")
            rule_json = self._encode_rules((alert.rule,))
            try:
                details_json = json.dumps(alert.details, sort_keys=True, separators=(",", ":"))
            except (TypeError, ValueError):
                raise ValueError("alert details must contain JSON-compatible values") from None
            prepared.append((
                ReadyAlert(
                    alert_id=None,
                    store=alert.store,
                    product_code=alert.product_code,
                    rule=alert.rule,
                    rule_key=alert.rule_key,
                    observation_id=alert.observation_id,
                    observed_at=observed_at,
                    details=alert.details,
                ),
                rule_json,
                details_json,
            ))

        inserted: list[ReadyAlert] = []
        with self._connection() as connection:
            for alert, rule_json, details_json in prepared:
                observation = connection.execute(
                    """SELECT store, product_code, observed_at FROM price_observation
                       WHERE id = ?""",
                    (alert.observation_id,),
                ).fetchone()
                observation_time = (
                    None
                    if observation is None
                    else self._timestamp_from_string(
                        observation["observed_at"], "monitor observation timestamp"
                    )
                )
                if (
                    observation is None
                    or observation["store"] != alert.store
                    or observation["product_code"] != alert.product_code
                    or observation_time != alert.observed_at
                ):
                    raise ValueError("alert must reference the exact matching monitor observation")
                existing = connection.execute(
                    """SELECT 1 FROM wishlist_ready_alert
                       WHERE store = ? AND product_code = ? AND rule_key = ? AND observation_id = ?""",
                    (alert.store, alert.product_code, alert.rule_key, alert.observation_id),
                ).fetchone()
                if existing is not None:
                    continue
                cursor = connection.execute(
                    """INSERT INTO wishlist_ready_alert (
                           store, product_code, rule_key, rule_json, observation_id,
                           observed_at, details_json
                       ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        alert.store,
                        alert.product_code,
                        alert.rule_key,
                        rule_json,
                        alert.observation_id,
                        alert.observed_at,
                        details_json,
                    ),
                )
                inserted.append(ReadyAlert(
                    alert_id=cursor.lastrowid,
                    store=alert.store,
                    product_code=alert.product_code,
                    rule=alert.rule,
                    rule_key=alert.rule_key,
                    observation_id=alert.observation_id,
                    observed_at=alert.observed_at,
                    details=alert.details,
                ))
        return inserted

    def list_ready_alerts(self, store: str, product_code: str) -> list[ReadyAlert]:
        self._validate_identity(store, product_code)
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT id, store, product_code, rule_key, rule_json,
                          observation_id, observed_at, details_json
                   FROM wishlist_ready_alert WHERE store = ? AND product_code = ?
                   ORDER BY id""",
                (store, product_code),
            ).fetchall()
        result = []
        for row in rows:
            rules = self._decode_rules(row["rule_json"])
            result.append(ReadyAlert(
                alert_id=row["id"],
                store=row["store"],
                product_code=row["product_code"],
                rule=rules[0],
                rule_key=row["rule_key"],
                observation_id=row["observation_id"],
                observed_at=row["observed_at"],
                details=json.loads(row["details_json"]),
            ))
        return result

    def list_offer_batches(self, store: str, product_code: str) -> list[LocalOfferBatch]:
        self._validate_identity(store, product_code)
        with self._connection() as connection:
            batches = connection.execute(
                """SELECT id, store, product_code, observation_id, recorded_at
                   FROM wishlist_offer_batch WHERE store = ? AND product_code = ?
                   ORDER BY recorded_at, id""",
                (store, product_code),
            ).fetchall()
            result = []
            for batch in batches:
                offers = connection.execute(
                    """SELECT position, minimum_quantity, intended_quantity,
                              offer_total_quantity, offer_total_minor,
                              single_unit_baseline_minor, currency
                       FROM wishlist_offer_detail WHERE batch_id = ? ORDER BY position""",
                    (batch["id"],),
                ).fetchall()
                result.append(LocalOfferBatch(
                    batch_id=batch["id"],
                    store=batch["store"],
                    product_code=batch["product_code"],
                    observation_id=batch["observation_id"],
                    recorded_at=batch["recorded_at"],
                    offers=tuple(LocalOfferDetail(**dict(offer)) for offer in offers),
                ))
        return result

    @staticmethod
    def _timestamp(value: datetime | None) -> str:
        if value is None:
            value = datetime.now(timezone.utc)
        if (
            not isinstance(value, datetime)
            or value.tzinfo is None
            or value.utcoffset() is None
        ):
            raise ValueError("recorded_at must be timezone-aware")
        return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

    @staticmethod
    def _parse_timestamp(value: object, field: str) -> datetime:
        if not isinstance(value, str):
            raise ValueError(f"{field} must be a valid timezone-aware timestamp")
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError(f"{field} must be a valid timezone-aware timestamp") from None
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(f"{field} must be a valid timezone-aware timestamp")
        return parsed.astimezone(timezone.utc)

    @classmethod
    def _timestamp_from_string(cls, value: object, field: str) -> str:
        return cls._parse_timestamp(value, field).isoformat().replace("+00:00", "Z")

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
        mode: str,
        rules: Sequence[WishlistRule],
    ) -> WishlistItem:
        cls._validate_identity(store, product_code)
        if type(desired_quantity) is not int or not 1 <= desired_quantity <= _MAX_MINOR:
            raise ValueError("desired_quantity must be a positive integer")
        if not isinstance(mode, str) or mode not in {"add_now", "when_convenient"}:
            raise ValueError("mode must be 'add_now' or 'when_convenient'")
        if not isinstance(rules, Sequence) or isinstance(rules, (str, bytes)):
            raise ValueError("rules must be a sequence of WishlistRule values")
        validated_rules = tuple(rules)
        for rule in validated_rules:
            cls._validate_rule(rule)
        return WishlistItem(
            store=store,
            product_code=product_code,
            desired_quantity=desired_quantity,
            mode=mode,
            rules=validated_rules,
        )

    @staticmethod
    def _validate_rule(rule: WishlistRule) -> None:
        if not isinstance(rule, WishlistRule):
            raise ValueError("each rule must be a WishlistRule")
        if type(rule.enabled) is not bool:
            raise ValueError("rule enabled must be a boolean")
        if not isinstance(rule.method, str) or rule.method not in {
            "target_total", "savings", "history_drop"
        }:
            raise ValueError("unsupported wishlist rule method")
        amount_set = rule.threshold_minor is not None
        percent_set = rule.threshold_percent is not None
        if amount_set == percent_set:
            raise ValueError("a rule must have exactly one amount or percentage threshold")
        if amount_set:
            if (
                type(rule.threshold_minor) is not int
                or not 0 <= rule.threshold_minor <= _MAX_MINOR
            ):
                raise ValueError("threshold_minor must be a non-negative integer")
            if not SQLiteWishlistStore._valid_currency(rule.currency):
                raise ValueError("amount thresholds require a three-letter uppercase currency")
        else:
            if rule.currency is not None:
                raise ValueError("percentage thresholds do not take a currency")
            if not isinstance(rule.threshold_percent, Decimal):
                raise ValueError("threshold_percent must be a Decimal")
            if not rule.threshold_percent.is_finite() or rule.threshold_percent < 0:
                raise ValueError("threshold_percent must be a finite non-negative value")
        if rule.method == "target_total" and not amount_set:
            raise ValueError("target_total rules require a fixed amount threshold")

    @staticmethod
    def _valid_currency(currency: object) -> bool:
        return isinstance(currency, str) and re.fullmatch(r"[A-Z]{3}", currency) is not None

    @staticmethod
    def _encode_rules(rules: Sequence[WishlistRule]) -> str:
        return json.dumps(
            [rule.to_dict() for rule in rules],
            sort_keys=True,
            separators=(",", ":"),
        )

    @staticmethod
    def _decode_rules(rules_json: str) -> tuple[WishlistRule, ...]:
        values = json.loads(rules_json)
        return tuple(
            WishlistRule(
                method=value["method"],
                threshold_minor=value["threshold_minor"],
                currency=value["currency"],
                threshold_percent=(
                    None
                    if value["threshold_percent"] is None
                    else Decimal(value["threshold_percent"])
                ),
                enabled=value["enabled"],
            )
            for value in values
        )

    @staticmethod
    def _write_item(
        connection: sqlite3.Connection,
        item: WishlistItem,
        rules_json: str,
    ) -> None:
        connection.execute(
            """INSERT INTO wishlist_item (
                   store, product_code, desired_quantity, mode, rules_json
               ) VALUES (?, ?, ?, ?, ?)
               ON CONFLICT (store, product_code) DO UPDATE SET
                 desired_quantity = excluded.desired_quantity,
                 mode = excluded.mode,
                 rules_json = excluded.rules_json""",
            (item.store, item.product_code, item.desired_quantity, item.mode, rules_json),
        )

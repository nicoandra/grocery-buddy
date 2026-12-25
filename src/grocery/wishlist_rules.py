from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from fractions import Fraction

from grocery.models import (
    ReadyAlert,
    RuleMatch,
    WishlistEvaluation,
    WishlistItem,
    WishlistReadinessSnapshot,
    WishlistRule,
)
from grocery.storage import SQLiteMonitorStore
from grocery.wishlist import SQLiteWishlistStore


class WishlistRuleService:
    """Evaluate local wishlist rules against existing monitor observations."""

    def __init__(self, store: SQLiteWishlistStore) -> None:
        self.store = store
        self.monitor = SQLiteMonitorStore(store.database_path)

    def evaluate_item(
        self,
        store: str,
        product_code: str,
        *,
        persist_alerts: bool = True,
    ) -> WishlistEvaluation:
        """Re-evaluate current readiness, optionally without persisting alerts."""
        if type(persist_alerts) is not bool:
            raise ValueError("persist_alerts must be a boolean")
        item = self.store.get_item(store, product_code)
        if item is None:
            raise ValueError("wishlist item does not exist")
        if item.mode == "add_now":
            return WishlistEvaluation(item=item, ready=True)

        history = self.monitor.price_history(product_code, store=store)
        if not history:
            return WishlistEvaluation(item=item, ready=False)
        current = max(history, key=lambda row: row["id"])
        try:
            observed_at = self._normalize_timestamp(current["observed_at"])
        except (TypeError, ValueError):
            return WishlistEvaluation(item=item, ready=False)

        batches = self.store.list_offer_batches(store, product_code)
        current_batch = next(
            (batch for batch in batches if batch.observation_id == current["id"]),
            None,
        )
        readiness_snapshot = WishlistReadinessSnapshot(
            current_observation_id=current["id"],
            current_offer_batch_id=(
                None if current_batch is None else current_batch.batch_id
            ),
        )
        matches: list[RuleMatch] = []
        for position, rule in enumerate(item.rules):
            if not rule.enabled:
                continue
            if rule.method == "history_drop":
                details = self._history_drop_details(rule, current, history, observed_at)
                if details is None:
                    continue
                matches.append(RuleMatch(
                    rule=rule,
                    rule_key=self._rule_key(position, rule),
                    observation_id=current["id"],
                    observed_at=observed_at,
                    details=details,
                ))
                continue
            if rule.method not in {"target_total", "savings"} or current_batch is None:
                continue
            matching_offers = []
            for offer in current_batch.offers:
                intended_quantity = offer.minimum_quantity * (
                    (item.desired_quantity + offer.minimum_quantity - 1)
                    // offer.minimum_quantity
                )
                if (
                    offer.intended_quantity != intended_quantity
                    or offer.offer_total_quantity != intended_quantity
                ):
                    continue
                baseline_total = offer.single_unit_baseline_minor * intended_quantity
                saving = baseline_total - offer.offer_total_minor
                if rule.method == "target_total":
                    matched = (
                        offer.currency == rule.currency
                        and offer.offer_total_minor <= rule.threshold_minor
                    )
                elif rule.threshold_minor is not None:
                    matched = (
                        offer.currency == rule.currency
                        and saving >= rule.threshold_minor
                    )
                else:
                    matched = (
                        baseline_total > 0
                        and Fraction(saving * 100, baseline_total)
                        >= Fraction(rule.threshold_percent)
                    )
                if matched:
                    matching_offers.append((offer, baseline_total, saving))
            if not matching_offers:
                continue
            details = {
                "method": rule.method,
                "threshold_minor": rule.threshold_minor,
                "threshold_percent": (
                    None if rule.threshold_percent is None else str(rule.threshold_percent)
                ),
                "currency": rule.currency,
                "batch_id": current_batch.batch_id,
                "observation_id": current["id"],
                "monitor_price_minor": current.get("price_minor"),
                "monitor_currency": current.get("currency"),
                "offers": [
                    {
                        "position": offer.position,
                        "minimum_quantity": offer.minimum_quantity,
                        "intended_quantity": offer.intended_quantity,
                        "offer_total_quantity": offer.offer_total_quantity,
                        "offer_total_minor": offer.offer_total_minor,
                        "single_unit_baseline_minor": offer.single_unit_baseline_minor,
                        "baseline_total_minor": baseline_total,
                        "saving_minor": saving,
                        "currency": offer.currency,
                    }
                    for offer, baseline_total, saving in matching_offers
                ],
                "intended_quantity": matching_offers[0][0].intended_quantity,
                "baseline_total_minor": matching_offers[0][1],
                "offer_total_minor": matching_offers[0][0].offer_total_minor,
                "saving_minor": matching_offers[0][2],
            }
            matches.append(RuleMatch(
                rule=rule,
                rule_key=self._rule_key(position, rule),
                observation_id=current["id"],
                observed_at=observed_at,
                details=details,
            ))

        candidates = [
            ReadyAlert(
                alert_id=None,
                store=store,
                product_code=product_code,
                rule=match.rule,
                rule_key=match.rule_key,
                observation_id=match.observation_id,
                observed_at=match.observed_at,
                details=match.details,
            )
            for match in matches
        ]
        new_alerts = (
            self.store.record_ready_alerts(candidates)
            if candidates and persist_alerts
            else []
        )
        return WishlistEvaluation(
            item=item,
            ready=bool(matches),
            matching_rules=tuple(matches),
            new_alerts=tuple(new_alerts),
            readiness_snapshot=readiness_snapshot,
        )

    def evaluate_all(self) -> list[WishlistEvaluation]:
        return [
            self.evaluate_item(item.store, item.product_code)
            for item in self.store.list_items()
        ]

    def list_alerts(self, store: str, product_code: str) -> list[ReadyAlert]:
        return self.store.list_ready_alerts(store, product_code)

    @classmethod
    def _history_drop_details(
        cls,
        rule: WishlistRule,
        current: dict[str, object],
        history: list[dict[str, object]],
        observed_at: str,
    ) -> dict[str, object] | None:
        current_price = current.get("price_minor")
        currency = current.get("currency")
        size = current.get("size")
        is_weighted = current.get("is_weighted")
        if (
            type(current_price) is not int
            or current_price < 0
            or not cls._valid_currency(currency)
            or not isinstance(size, str)
            or not size.strip()
            or type(is_weighted) is not bool
        ):
            return None
        if rule.threshold_minor is not None and rule.currency != currency:
            return None

        current_time = cls._parse_timestamp(observed_at)
        boundary = current_time - timedelta(days=90)
        eligible: list[tuple[int, int, str]] = []
        for observation in history:
            if observation.get("id") == current.get("id"):
                continue
            if (
                observation.get("store") != current.get("store")
                or observation.get("product_code") != current.get("product_code")
                or observation.get("currency") != currency
                or observation.get("size") != size
                or type(observation.get("is_weighted")) is not bool
                or observation.get("is_weighted") != is_weighted
            ):
                continue
            price = observation.get("price_minor")
            if type(price) is not int or price < 0:
                continue
            try:
                prior_time = cls._parse_timestamp(observation.get("observed_at"))
            except (TypeError, ValueError):
                continue
            if not boundary <= prior_time < current_time:
                continue
            eligible.append((
                price,
                observation["id"],
                cls._normalize_timestamp(observation["observed_at"]),
            ))
        if not eligible:
            return None
        prior_price, prior_id, prior_time_text = max(
            eligible, key=lambda value: (value[0], value[1])
        )
        drop = prior_price - current_price
        if rule.threshold_minor is not None:
            matched = drop >= rule.threshold_minor
        else:
            matched = (
                prior_price > 0
                and Fraction(drop * 100, prior_price) >= Fraction(rule.threshold_percent)
            )
        if not matched:
            return None
        return {
            "method": rule.method,
            "threshold_minor": rule.threshold_minor,
            "threshold_percent": (
                None if rule.threshold_percent is None else str(rule.threshold_percent)
            ),
            "currency": currency,
            "prior_observation_id": prior_id,
            "prior_observed_at": prior_time_text,
            "observed_at": observed_at,
            "prior_price_minor": prior_price,
            "current_price_minor": current_price,
            "drop_minor": drop,
        }

    @staticmethod
    def _valid_currency(currency: object) -> bool:
        return (
            isinstance(currency, str)
            and len(currency) == 3
            and currency.isascii()
            and currency.isalpha()
            and currency.isupper()
        )

    @staticmethod
    def _rule_key(position: int, rule: WishlistRule) -> str:
        return json.dumps(
            {"position": position, "rule": rule.to_dict()},
            sort_keys=True,
            separators=(",", ":"),
        )

    @staticmethod
    def _parse_timestamp(value: object) -> datetime:
        if not isinstance(value, str):
            raise ValueError("observation timestamp is invalid")
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("observation timestamp is invalid")
        return parsed.astimezone(timezone.utc)

    @classmethod
    def _normalize_timestamp(cls, value: object) -> str:
        return cls._parse_timestamp(value).isoformat().replace("+00:00", "Z")

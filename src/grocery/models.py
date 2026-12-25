from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class Product:
    """Normalized product data; unavailable merchant data stays ``None``."""

    store: str
    external_id: str | None = None
    variant_id: str | None = None
    name: str | None = None
    description: str | None = None
    url: str | None = None
    image_url: str | None = None
    price: float | None = None
    regular_price: float | None = None
    currency: str | None = None
    package_quantity: float | None = None
    package_unit: str | None = None
    unit_price: float | None = None
    unit_price_unit: str | None = None
    available: bool | None = None
    on_sale: bool | None = None
    retrieved_at: str | None = None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class WishlistRule:
    """One enabled or disabled local price rule; money uses integer minor units."""

    method: str
    threshold_minor: int | None = None
    currency: str | None = None
    threshold_percent: Decimal | None = None
    enabled: bool = True

    @property
    def threshold_type(self) -> str:
        return "percentage" if self.threshold_percent is not None else "amount"

    def to_dict(self) -> dict[str, object]:
        result = asdict(self)
        if self.threshold_percent is not None:
            result["threshold_percent"] = str(self.threshold_percent)
        return result


@dataclass(frozen=True, slots=True, kw_only=True)
class LocalOfferInput:
    minimum_quantity: int
    offer_total_quantity: int
    offer_total_minor: int
    single_unit_baseline_minor: int
    currency: str


@dataclass(frozen=True, slots=True, kw_only=True)
class LocalOfferDetail:
    position: int
    minimum_quantity: int
    intended_quantity: int
    offer_total_quantity: int
    offer_total_minor: int
    single_unit_baseline_minor: int
    currency: str


@dataclass(frozen=True, slots=True, kw_only=True)
class LocalOfferBatch:
    batch_id: int
    store: str
    product_code: str
    observation_id: int
    recorded_at: str
    offers: tuple[LocalOfferDetail, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class RuleMatch:
    rule: WishlistRule
    rule_key: str
    observation_id: int
    observed_at: str
    details: dict[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadyAlert:
    alert_id: int | None
    store: str
    product_code: str
    rule: WishlistRule
    rule_key: str
    observation_id: int
    observed_at: str
    details: dict[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class WishlistReadinessSnapshot:
    current_observation_id: int | None
    current_offer_batch_id: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class WishlistEvaluation:
    item: WishlistItem
    ready: bool
    matching_rules: tuple[RuleMatch, ...] = ()
    new_alerts: tuple[ReadyAlert, ...] = ()
    readiness_snapshot: WishlistReadinessSnapshot | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class WishlistItem:
    store: str
    product_code: str
    desired_quantity: int
    mode: str = "add_now"
    rules: tuple[WishlistRule, ...] = ()

    def to_dict(self) -> dict[str, object]:
        result = asdict(self)
        result["rules"] = [rule.to_dict() for rule in self.rules]
        return result


@dataclass(frozen=True, slots=True, kw_only=True)
class SimulatedCartItem:
    """One locally persisted cart item; it is not a retailer cart line."""

    store: str
    product_code: str
    desired_quantity: int
    effective_quantity: int

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class CartLine:
    product: Product
    quantity: int

    def to_dict(self) -> dict[str, object]:
        return {"product": self.product.to_dict(), "quantity": self.quantity}

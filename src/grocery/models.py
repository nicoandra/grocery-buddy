from dataclasses import asdict, dataclass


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
class WishlistItem:
    store: str
    product_code: str
    desired_quantity: int

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class CartLine:
    product: Product
    quantity: int

    def to_dict(self) -> dict[str, object]:
        return {"product": self.product.to_dict(), "quantity": self.quantity}

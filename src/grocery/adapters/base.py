from collections.abc import Mapping, Sequence
from typing import Protocol

from grocery.models import CartLine, Product


class UnsupportedOperation(RuntimeError):
    """An adapter cannot provide the requested operation; the CLI exits nonzero."""


class Adapter(Protocol):
    """Contract implemented independently by each merchant adapter."""

    store: str

    def search(self, query: str) -> Sequence[Product]: ...

    def get_product(self, product_id: str) -> Product: ...

    def list_cart(self) -> Sequence[CartLine]: ...

    def add_to_cart(
        self, product_id: str, quantity: int
    ) -> Mapping[str, object] | None:
        """Return a handoff mapping, or None only after completing the mutation."""
        ...

    def remove_from_cart(self, product_id: str) -> None: ...

    def verify(self) -> Mapping[str, object]: ...

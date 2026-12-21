from importlib import import_module

from .base import Adapter, UnsupportedOperation

STORES = ("metro", "duff")
_registry: dict[str, Adapter] = {}


def register_adapter(adapter: Adapter) -> None:
    """Register one adapter; merchant modules call this when imported."""
    if adapter.store not in STORES:
        raise ValueError(f"unsupported store {adapter.store!r}; choose metro or duff")
    if adapter.store in _registry:
        raise ValueError(f"an adapter is already registered for {adapter.store}")
    _registry[adapter.store] = adapter


def get_adapter(store: str) -> Adapter:
    if store not in STORES:
        raise UnsupportedOperation(f"unknown store {store!r}; choose metro or duff")

    if store not in _registry:
        module_name = f"{__name__}.{store}"
        try:
            import_module(module_name)
        except ModuleNotFoundError as exc:
            if exc.name == module_name:
                raise UnsupportedOperation(
                    f"the {store} adapter is not implemented yet"
                ) from None
            raise

    try:
        return _registry[store]
    except KeyError:
        raise UnsupportedOperation(
            f"the {store} adapter module did not register an adapter"
        ) from None


__all__ = [
    "Adapter",
    "STORES",
    "UnsupportedOperation",
    "get_adapter",
    "register_adapter",
]

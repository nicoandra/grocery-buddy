import json
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from grocery.adapters import UnsupportedOperation, register_adapter
from grocery.models import Product


_UCP_ENDPOINT = "https://chezduff.myshopify.com/api/ucp/mcp"
_UCP_PROFILE = "https://shopify.dev/ucp/agent-profiles/examples/2026-08-25/valid-with-capabilities.json"
_SEARCH_LIMIT = 3
_TIMEOUT_SECONDS = 10
_CONTEXT = {
    "address_country": "CA",
    "address_region": "QC",
    "language": "fr-CA",
    "currency": "CAD",
}


def _mapping(value: object, label: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise UnsupportedOperation(f"Chez Duff UCP returned an unexpected {label} response shape")
    return value


def _call_catalog_tool(name: str, catalog: Mapping[str, object]) -> Mapping[str, object]:
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": name,
            "arguments": {
                "meta": {"ucp-agent": {"profile": _UCP_PROFILE}},
                "catalog": dict(catalog),
            },
        },
    }
    request = Request(
        _UCP_ENDPOINT,
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "grocery-integration-poc",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
            status = getattr(response, "status", 200)
            if not isinstance(status, int) or not 200 <= status < 300:
                raise UnsupportedOperation(
                    f"Chez Duff UCP {name} request returned HTTP {status}"
                )
            body = response.read()
    except HTTPError as exc:
        raise UnsupportedOperation(
            f"Chez Duff UCP {name} request failed with HTTP {exc.code}"
        ) from None
    except (URLError, TimeoutError, OSError):
        raise UnsupportedOperation(
            f"Chez Duff UCP {name} request failed before returning a response"
        ) from None

    try:
        response_data = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise UnsupportedOperation("Chez Duff UCP returned invalid JSON") from None
    envelope = _mapping(response_data, "JSON-RPC")
    error = envelope.get("error")
    if error is not None:
        error_data = _mapping(error, "JSON-RPC error")
        message = error_data.get("message")
        detail = f": {message}" if isinstance(message, str) and message else ""
        raise UnsupportedOperation(f"Chez Duff UCP {name} failed{detail}")

    result = _mapping(envelope.get("result"), "JSON-RPC result")
    if result.get("isError") is True:
        raise UnsupportedOperation(f"Chez Duff UCP {name} returned a tool error")
    return _mapping(result.get("structuredContent"), "structured catalog")


def _catalog_products(response: Mapping[str, object]) -> Sequence[object]:
    products = response.get("products")
    if not isinstance(products, Sequence) or isinstance(products, (str, bytes, bytearray)):
        raise UnsupportedOperation("Chez Duff UCP returned an unexpected products response shape")
    return products


def _identifier(value: object) -> str | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, str)) and str(value).strip():
        return str(value).strip()
    return None


def _money(value: object) -> tuple[float | None, str | None, int | None]:
    if not isinstance(value, Mapping):
        return None, None, None
    amount = value.get("amount")
    currency = value.get("currency")
    if (
        type(amount) is not int
        or amount < 0
        or not isinstance(currency, str)
        or len(currency) != 3
    ):
        return None, currency if isinstance(currency, str) else None, None
    return amount / 100, currency.upper(), amount


def _description(value: object) -> str | None:
    if not isinstance(value, Mapping):
        return None
    plain = value.get("plain")
    return plain.strip() if isinstance(plain, str) and plain.strip() else None


def _product_image(product: Mapping[str, object]) -> str | None:
    media = product.get("media")
    if not isinstance(media, Sequence) or isinstance(media, (str, bytes, bytearray)):
        return None
    for item in media:
        if not isinstance(item, Mapping) or item.get("type") != "image":
            continue
        image_url = item.get("url")
        if isinstance(image_url, str) and urlsplit(image_url).scheme in {"http", "https"}:
            return image_url
    return None


def _product_url(product: Mapping[str, object], variant: Mapping[str, object] | None) -> str | None:
    for value in (variant.get("url") if variant else None, product.get("url")):
        if isinstance(value, str) and urlsplit(value).scheme in {"http", "https"}:
            return value
    return None


def _products_from_catalog(response: Mapping[str, object]) -> list[Product]:
    results: list[Product] = []
    for value in _catalog_products(response):
        product = _mapping(value, "product")
        product_id = _identifier(product.get("id"))
        title = product.get("title")
        if not product_id or not isinstance(title, str) or not title.strip():
            raise UnsupportedOperation("Chez Duff UCP returned a product without an ID or name")

        variants = product.get("variants")
        if not isinstance(variants, Sequence) or isinstance(variants, (str, bytes, bytearray)):
            raise UnsupportedOperation("Chez Duff UCP returned an unexpected variants response shape")
        for value in variants:
            variant = _mapping(value, "variant")
            variant_id = _identifier(variant.get("id"))
            variant_title = variant.get("title")
            name = title.strip()
            if isinstance(variant_title, str) and variant_title.strip() not in {"", "Default Title"}:
                variant_title = variant_title.strip()
                name = (
                    variant_title
                    if variant_title.casefold().startswith(title.strip().casefold())
                    else f"{title.strip()} - {variant_title}"
                )

            price, currency, amount = _money(variant.get("price"))
            regular_price, regular_currency, regular_amount = _money(variant.get("list_price"))
            if regular_currency != currency:
                regular_price = None
                regular_amount = None
            availability = variant.get("availability")
            available = availability.get("available") if isinstance(availability, Mapping) else None
            if not isinstance(available, bool):
                available = variant.get("available")
            if not isinstance(available, bool):
                available = None

            results.append(
                Product(
                    store="duff",
                    external_id=product_id,
                    variant_id=variant_id,
                    name=name,
                    description=_description(product.get("description")),
                    url=_product_url(product, variant),
                    image_url=_product_image(product),
                    price=price,
                    regular_price=regular_price,
                    currency=currency or regular_currency,
                    available=available,
                    on_sale=(
                        amount < regular_amount
                        if amount is not None and regular_amount is not None
                        else None
                    ),
                    retrieved_at=datetime.now(timezone.utc).isoformat(),
                )
            )
    return results


def _lookup_id(product_id: str) -> str:
    if product_id.isdecimal():
        return f"gid://shopify/Product/{product_id}"
    if product_id.startswith(("gid://shopify/Product/", "gid://shopify/ProductVariant/")):
        return product_id
    if urlsplit(product_id).scheme in {"http", "https"}:
        return product_id
    raise UnsupportedOperation("Chez Duff product lookup requires a Shopify product or variant ID")


def _cart_variant_id(value: str) -> str | None:
    if value.isdecimal():
        return value
    prefix = "gid://shopify/ProductVariant/"
    if value.startswith(prefix) and value[len(prefix) :].isdecimal():
        return value[len(prefix) :]
    return None


class DuffAdapter:
    store = "duff"

    def search(self, query: str) -> list[Product]:
        query = query.strip()
        if not query:
            return []
        response = _call_catalog_tool(
            "search_catalog",
            {
                "query": query,
                "context": _CONTEXT,
                "pagination": {"limit": _SEARCH_LIMIT},
            },
        )
        return _products_from_catalog(response)

    def get_product(self, product_id: str) -> Product:
        response = _call_catalog_tool(
            "lookup_catalog",
            {"ids": [_lookup_id(product_id)], "context": _CONTEXT},
        )
        results = _products_from_catalog(response)
        if not results:
            raise UnsupportedOperation("Chez Duff UCP found no matching product")
        return next((product for product in results if product.available is True), results[0])

    def add_to_cart(self, product_id: str, quantity: int) -> Mapping[str, object]:
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise UnsupportedOperation("Chez Duff cart quantity must be a positive integer")

        variant_id = _cart_variant_id(product_id)
        product_url = None
        if variant_id is None:
            results = _products_from_catalog(
                _call_catalog_tool(
                    "lookup_catalog",
                    {"ids": [_lookup_id(product_id)], "context": _CONTEXT},
                )
            )
            available = [
                product
                for product in results
                if product.available is True and product.variant_id
            ]
            if len(available) != 1:
                raise UnsupportedOperation(
                    "select an exact variant ID from search results before requesting a Chez Duff cart handoff"
                )
            variant_id = _cart_variant_id(available[0].variant_id)
            product_url = available[0].url
            if variant_id is None:
                raise UnsupportedOperation("Chez Duff returned a variant ID that cannot form a cart handoff")

        query = urlencode({"id": variant_id, "quantity": quantity})
        handoff: dict[str, object] = {
            "status": "requires_browser",
            "operation": "cart_add",
            "store": "duff",
            "product_id": product_id,
            "variant_id": variant_id,
            "quantity": quantity,
            "url": f"https://chezduff.ca/cart/add?{query}",
            "cart_mutated": False,
        }
        if product_url:
            handoff["product_url"] = product_url
        return handoff

    def list_cart(self) -> list[object]:
        raise UnsupportedOperation(
            "Chez Duff cart listing requires the same browser session; this adapter does not access browser cookies or cart tokens"
        )

    def remove_from_cart(self, product_id: str) -> None:
        raise UnsupportedOperation(
            "Chez Duff cart removal requires the same browser session; this adapter does not access browser cookies or cart tokens"
        )

    def verify(self) -> Mapping[str, object]:
        return {
            "store": "duff",
            "status": "PARTIAL",
            "search": "public UCP catalog",
            "cart_add": "browser handoff only; the CLI does not mutate a cart",
            "cart_list_remove": "unsupported without access to the browser session",
        }


register_adapter(DuffAdapter())

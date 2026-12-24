import asyncio
import hashlib
import hmac
import os
import re
import sys
from collections.abc import Awaitable, Callable, Mapping, Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import TypeVar
from urllib.parse import urlsplit

from grocery.adapters import register_adapter
from grocery.adapters.base import UnsupportedOperation
from grocery.models import CartLine, Product


_LANGUAGE = "fr"
_MAX_PURCHASED_PAGES = 50
_SNAPSHOT_RESULT = TypeVar("_SNAPSHOT_RESULT")
_PRODUCT_CODE = re.compile(r"\d{1,14}\Z")
_STORE_ID = re.compile(r"\d{1,8}\Z")
_SIZE = re.compile(r"\s*(\d+(?:[.,]\d+)?)\s*(g|kg|ml|l)\s*\Z", re.IGNORECASE)
_UNIT_PRICE = re.compile(
    r"\s*(\d+(?:[.,]\d+)?)\s*\$\s*/\s*((?:\d+(?:[.,]\d+)?\s*)?(?:g|kg|ml|l))\s*\Z",
    re.IGNORECASE,
)


def _mapping(value: object, label: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise UnsupportedOperation(f"Metro MCP returned an unexpected {label} response shape")
    return value


def _sequence(value: object, label: str) -> Sequence[object]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise UnsupportedOperation(f"Metro MCP returned an unexpected {label} response shape")
    return value


def _amount(value: object) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        amount = Decimal(str(value).replace(",", "."))
    except (InvalidOperation, ValueError):
        return None
    return float(amount) if amount.is_finite() and amount >= 0 else None


def _code(value: object) -> str:
    if isinstance(value, str) and _PRODUCT_CODE.fullmatch(value):
        return value
    raise UnsupportedOperation("Metro requires the exact numeric product code returned by search")


def _store_id(value: object) -> str:
    if isinstance(value, str) and _STORE_ID.fullmatch(value):
        return value
    raise UnsupportedOperation("Metro requires the exact numeric store id returned by find_stores")

def _postal_code(value: object) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    raise UnsupportedOperation("Metro pickup-store lookup requires a Canadian postal code")

def _text(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _url(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    parsed = urlsplit(value)
    return value if parsed.scheme in {"http", "https"} and parsed.netloc else None


def _boolean(value: object) -> bool | None:
    return value if isinstance(value, bool) else None


def _package_size(value: object, weighted: bool = False) -> tuple[float | None, str | None]:
    if weighted or not isinstance(value, str):
        return None, None
    match = _SIZE.fullmatch(value)
    if not match:
        return None, None
    return _amount(match.group(1)), match.group(2).lower()


def _unit_price(value: object) -> tuple[float | None, str | None]:
    if not isinstance(value, str):
        return None, None
    match = _UNIT_PRICE.fullmatch(value)
    if not match:
        return None, None
    return _amount(match.group(1)), re.sub(r"\s+", " ", match.group(2)).strip().lower()


def _cookie_file() -> Path:
    raw_path = os.environ.get("METRO_COOKIES_FILE")
    if not raw_path or not raw_path.strip():
        raise UnsupportedOperation(
            "Set METRO_COOKIES_FILE to an existing dedicated Metro test-session cookie file; no MCP process was started"
        )
    confirmed_raw_path = os.environ.get("METRO_TEST_SESSION_CONFIRMED_FOR")
    if not confirmed_raw_path or not confirmed_raw_path.strip():
        raise UnsupportedOperation(
            "Set METRO_TEST_SESSION_CONFIRMED_FOR to the exact cookie path only after confirming the dedicated test session; no MCP process was started"
        )
    confirmed_sha256 = os.environ.get("METRO_TEST_SESSION_CONFIRMED_SHA256")
    if not confirmed_sha256 or not re.fullmatch(r"[0-9a-f]{64}", confirmed_sha256):
        raise UnsupportedOperation(
            "Set METRO_TEST_SESSION_CONFIRMED_SHA256 to the lowercase SHA-256 of the confirmed test-session cookie file; no MCP process was started"
        )
    try:
        path = Path(raw_path).expanduser().resolve(strict=False)
        confirmed_path = Path(confirmed_raw_path).expanduser().resolve(strict=False)
        default_path = (Path.home() / ".metro-inc-mcp" / "moiid-cookies.json").resolve(strict=False)
    except (OSError, RuntimeError, ValueError):
        raise UnsupportedOperation(
            "Metro cookie paths could not be safely normalized; no MCP process was started"
        ) from None
    if path != confirmed_path:
        raise UnsupportedOperation(
            "METRO_TEST_SESSION_CONFIRMED_FOR must resolve to METRO_COOKIES_FILE; no MCP process was started"
        )
    if path == default_path:
        raise UnsupportedOperation(
            "METRO_COOKIES_FILE must name a dedicated test-session file, not the upstream default cookie path; no MCP process was started"
        )
    try:
        exists = path.is_file()
    except (OSError, ValueError):
        exists = False
    if not exists:
        raise UnsupportedOperation(
            "METRO_COOKIES_FILE must point to an existing dedicated test-session cookie file; no MCP process was started"
        )
    try:
        current_sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
    except (OSError, ValueError):
        raise UnsupportedOperation(
            "Metro could not verify the confirmed test-session cookie file; no MCP process was started"
        ) from None
    if not hmac.compare_digest(confirmed_sha256, current_sha256):
        raise UnsupportedOperation(
            "METRO_TEST_SESSION_CONFIRMED_SHA256 does not match METRO_COOKIES_FILE; no MCP process was started"
        )
    return path


def _call_tool_session(
    operation: Callable[
        [Callable[[str, Mapping[str, object]], Awaitable[Mapping[str, object]]]],
        Awaitable[_SNAPSHOT_RESULT],
    ]
) -> _SNAPSHOT_RESULT:
    """Run related read-only tools through one confirmed MCP process/session."""
    cookie_file = _cookie_file()
    try:
        from mcp import Client, StdioServerParameters
    except ImportError:
        raise UnsupportedOperation("Install the optional Metro dependencies with the project's metro extra") from None

    server = StdioServerParameters(
        command=sys.executable,
        args=["-I", "-m", "metro_inc_mcp"],
        env={
            "METRO_COOKIES_FILE": str(cookie_file),
            "METRO_BANNER": "metro",
            "METRO_LANGUAGE": _LANGUAGE,
        },
    )

    async def call() -> _SNAPSHOT_RESULT:
        async with Client(server) as client:
            async def invoke(name: str, arguments: Mapping[str, object]) -> Mapping[str, object]:
                try:
                    result = await client.call_tool(name, dict(arguments))
                except Exception:
                    raise UnsupportedOperation(
                        f"Metro MCP {name} failed; check the dedicated test session and stop on any CAPTCHA, MFA, or access-control denial"
                    ) from None
                if getattr(result, "is_error", False) is True:
                    raise UnsupportedOperation(
                        f"Metro MCP {name} returned a tool error; stop if Metro showed a CAPTCHA, MFA, or access-control denial"
                    )
                structured = getattr(result, "structured_content", None)
                if not isinstance(structured, Mapping):
                    raise UnsupportedOperation(f"Metro MCP {name} returned no structured result; no success was inferred")
                return structured

            return await operation(invoke)

    try:
        return asyncio.run(call())
    except UnsupportedOperation:
        raise
    except Exception:
        raise UnsupportedOperation(
            "Metro MCP read-only snapshot failed; check the dedicated test session and stop on any CAPTCHA, MFA, or access-control denial"
        ) from None


def _purchased_page(response: object, requested_page: int) -> tuple[int, list[Mapping[str, object]]]:
    if not isinstance(response, Mapping):
        raise UnsupportedOperation("Metro purchased-products response was not an object")
    page = response.get("page")
    if type(page) is not int or page != requested_page:
        raise UnsupportedOperation("Metro returned an unexpected purchased-products page")
    total = response.get("total")
    if type(total) is not int or total < 0:
        raise UnsupportedOperation("Metro purchased-products total was missing or invalid")
    products = response.get("products")
    if not isinstance(products, Sequence) or isinstance(products, (str, bytes, bytearray)):
        raise UnsupportedOperation("Metro purchased-products response did not contain a product list")
    if any(not isinstance(product, Mapping) for product in products):
        raise UnsupportedOperation("Metro purchased-products page contained an invalid product")
    return total, list(products)


def _call_tool(name: str, arguments: Mapping[str, object]) -> Mapping[str, object]:
    cookie_file = _cookie_file()
    try:
        from mcp import Client, StdioServerParameters
    except ImportError:
        raise UnsupportedOperation("Install the optional Metro dependencies with the project's metro extra") from None

    try:
        server = StdioServerParameters(
            command=sys.executable,
            args=["-I", "-m", "metro_inc_mcp"],
            env={
                "METRO_COOKIES_FILE": str(cookie_file),
                "METRO_BANNER": "metro",
                "METRO_LANGUAGE": _LANGUAGE,
            },
        )

        async def call() -> object:
            async with Client(server) as client:
                return await client.call_tool(name, dict(arguments))

        result = asyncio.run(call())
    except Exception:
        raise UnsupportedOperation(
            f"Metro MCP {name} failed; check the dedicated test session and stop on any CAPTCHA, MFA, or access-control denial"
        ) from None

    if getattr(result, "is_error", False) is True:
        raise UnsupportedOperation(
            f"Metro MCP {name} returned a tool error; stop if Metro showed a CAPTCHA, MFA, or access-control denial"
        )
    structured = getattr(result, "structured_content", None)
    if not isinstance(structured, Mapping):
        raise UnsupportedOperation(f"Metro MCP {name} returned no structured result; no success was inferred")
    return structured


def _product(value: object) -> Product:
    data = _mapping(value, "product")
    code = _code(data.get("code"))
    name = _text(data.get("name"))
    if name is None:
        raise UnsupportedOperation("Metro MCP returned a product without a name")

    price = _amount(data.get("price"))
    regular_price = _amount(data.get("regular_price"))
    package_quantity, package_unit = _package_size(data.get("size"), data.get("is_weighted") is True)
    unit_price, unit_price_unit = _unit_price(data.get("unit_price"))
    return Product(
        store="metro",
        external_id=code,
        name=name,
        url=_url(data.get("url")),
        price=price,
        regular_price=regular_price,
        currency="CAD" if price is not None or regular_price is not None else None,
        package_quantity=package_quantity,
        package_unit=package_unit,
        unit_price=unit_price,
        unit_price_unit=unit_price_unit,
        on_sale=_boolean(data.get("on_sale")),
    )


def _search_products(response: Mapping[str, object]) -> list[Product]:
    products = _sequence(response.get("products"), "products")
    if not products:
        if type(response.get("total")) is int and response["total"] == 0:
            return []
        raise UnsupportedOperation("Metro MCP returned no products without confirming a zero-result search")
    return [_product(value) for value in products]


def _cart_line(value: object) -> CartLine:
    data = _mapping(value, "cart line")
    code = _code(data.get("code"))
    name = _text(data.get("name"))
    quantity = data.get("quantity")
    if name is None or type(quantity) is not int or quantity < 1:
        raise UnsupportedOperation("Metro MCP returned an incomplete cart line")
    price = _amount(data.get("price"))
    package_quantity, package_unit = _package_size(data.get("size"), data.get("approximate") is True)
    return CartLine(
        product=Product(
            store="metro",
            external_id=code,
            name=name,
            price=price,
            currency="CAD" if price is not None else None,
            package_quantity=package_quantity,
            package_unit=package_unit,
            available=_boolean(data.get("available")),
            on_sale=_boolean(data.get("on_sale")),
        ),
        quantity=quantity,
    )


class MetroAdapter:
    store = "metro"

    def search(self, query: str) -> list[Product]:
        query = query.strip()
        if not query:
            raise UnsupportedOperation("Metro product search requires a non-empty query")
        response = _call_tool("search_products", {"query": query, "page": 1, "language": _LANGUAGE})
        return _search_products(response)

    def find_stores(self, postal_code: str) -> Mapping[str, object]:
        postal_code = _postal_code(postal_code)
        response = _call_tool("find_stores", {"postal_code": postal_code, "language": _LANGUAGE})
        result_postal_code = _text(response.get("postal_code"))
        stores = _sequence(response.get("stores"), "store list")
        if result_postal_code is None:
            raise UnsupportedOperation("Metro MCP returned a store list without a postal code")

        candidates = []
        for value in stores:
            data = _mapping(value, "store")
            store_id = _store_id(data.get("store_id"))
            name = _text(data.get("name"))
            if name is None:
                raise UnsupportedOperation("Metro MCP returned a store without a name")
            candidates.append({
                "store_id": store_id,
                "name": name,
                "address": _text(data.get("address")),
            })
        return {"postal_code": result_postal_code, "stores": candidates}

    def set_pickup_store(self, store_id: str, postal_code: str) -> Mapping[str, object]:
        store_id = _store_id(store_id)
        postal_code = _postal_code(postal_code)
        response = _call_tool("set_pickup_store", {"store_id": store_id, "postal_code": postal_code})
        if response.get("store_id") != store_id or response.get("store_changed") is not True:
            raise UnsupportedOperation(
                "Metro did not confirm the requested store change; inspect the dedicated cart and do not retry blindly"
            )
        return {
            "store_id": store_id,
            "store_name": _text(response.get("store_name")),
            "service_type": _text(response.get("service_type")),
            "store_changed": _boolean(response.get("store_changed")),
            "timeslot": _text(response.get("timeslot")),
        }

    def get_product(self, product_id: str) -> Product:
        raise UnsupportedOperation(
            "Metro product lookup by ID is unsupported by the upstream MCP; use search results and the exact product code"
        )

    def view_favorites(self) -> Mapping[str, object]:
        """Return the raw, read-only Metro favorites response for monitor ingestion."""
        return _call_tool("view_favorites", {"language": _LANGUAGE})

    def view_purchased_products(self, page: int = 1) -> Mapping[str, object]:
        """Return one raw, read-only page of Metro purchased products (with today's prices)."""
        if type(page) is not int or not 1 <= page <= 50:
            raise UnsupportedOperation("Metro purchased-products page must be an integer from 1 to 50")
        return _call_tool("view_purchased_products", {"page": page, "language": _LANGUAGE})

    def view_monitor_snapshot(
        self,
    ) -> tuple[Mapping[str, object], dict[str, object], int, int]:
        """Fetch favorites and all purchased pages within one confirmed MCP session."""
        async def collect(call_tool):
            favorites = await call_tool("view_favorites", {"language": _LANGUAGE})
            first_page = await call_tool("view_purchased_products", {"page": 1, "language": _LANGUAGE})
            total, products = _purchased_page(first_page, 1)
            if total == 0:
                if products:
                    raise UnsupportedOperation("Metro reported zero purchased products but returned products")
                return favorites, {**first_page, "products": products}, total, 1
            if not products or len(products) > total:
                raise UnsupportedOperation("Metro returned an incomplete purchased-products page")

            page = 1
            while len(products) < total:
                if page >= _MAX_PURCHASED_PAGES:
                    raise UnsupportedOperation("Metro purchased-products pagination exceeded 50 pages")
                page += 1
                response = await call_tool("view_purchased_products", {"page": page, "language": _LANGUAGE})
                page_total, page_products = _purchased_page(response, page)
                if page_total != total:
                    raise UnsupportedOperation("Metro purchased-products total changed during pagination")
                if not page_products:
                    raise UnsupportedOperation(
                        "Metro purchased-products pagination is incomplete; the reported total was not reached"
                    )
                products.extend(page_products)
                if len(products) > total:
                    raise UnsupportedOperation("Metro purchased-products pages exceeded the reported total")

            return favorites, {**first_page, "products": products}, total, page

        return _call_tool_session(collect)

    def list_cart(self) -> list[CartLine]:
        response = _call_tool("view_cart", {"language": _LANGUAGE})
        return [_cart_line(value) for value in _sequence(response.get("lines"), "cart lines")]

    def add_to_cart(self, product_id: str, quantity: int) -> None:
        code = _code(product_id)
        if type(quantity) is not int or not 1 <= quantity <= 99:
            raise UnsupportedOperation("Metro cart quantity must be an integer from 1 to 99")
        response = _call_tool("add_to_cart", {"items": [{"product_code": code, "quantity": quantity}]})
        added = _sequence(response.get("added"), "cart add")
        warnings = _sequence(response.get("warnings"), "cart add warnings")
        if len(added) != 1 or warnings:
            raise UnsupportedOperation("Metro cart add was partial or ambiguous; inspect the dedicated test cart and do not retry blindly")
        item = _mapping(added[0], "cart add item")
        if (
            item.get("code") != code
            or item.get("status") != "success"
            or type(item.get("requested_quantity")) is not int
            or item["requested_quantity"] != quantity
            or item.get("available") is False
        ):
            raise UnsupportedOperation("Metro did not explicitly confirm the requested cart add; inspect the dedicated test cart")
        return None

    def remove_from_cart(self, product_id: str) -> None:
        code = _code(product_id)
        response = _call_tool("remove_from_cart", {"product_code": code})
        if response.get("removed_code") != code:
            raise UnsupportedOperation("Metro did not explicitly confirm the requested cart removal; inspect the dedicated test cart")
        return None

    def verify(self) -> Mapping[str, object]:
        raise UnsupportedOperation(
            "Metro live verification is blocked until a dedicated test session is provisioned; offline tests are not merchant evidence"
        )


metro_adapter = MetroAdapter()
register_adapter(metro_adapter)

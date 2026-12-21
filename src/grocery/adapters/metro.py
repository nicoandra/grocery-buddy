import re
from collections.abc import Mapping
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from grocery.adapters import register_adapter
from grocery.adapters.base import UnsupportedOperation
from grocery.models import CartLine, Product


_BASE_URL = "https://www.metro.ca"
_AUTOCOMPLETE_PATH = "/autocompleteSearchProducts"
_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
_PRICE_PATTERNS = (
    re.compile(r"(\d{1,3}(?:[\s\u00a0\u202f]\d{3})+|\d+),(\d{2})"),
    re.compile(r"(\d{1,3}(?:,\d{3})+|\d+)\.(\d{2})"),
)
_SIZE_PATTERN = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*(g|kg|ml|l)\s*$", re.IGNORECASE)
_TOTAL_PATTERN = re.compile(r"(\d[\d\s\u00a0,]*)\s*(?:résultats?|results?)\b", re.IGNORECASE)
_AUTOCOMPLETE_TOTAL_PATTERN = re.compile(
    r"(?:résultats?|results?|produits|products)\s*\((\d[\d\s\u00a0\u202f,]*)\)",
    re.IGNORECASE,
)
_TEXT_CLASSES = {
    "pricing__sale-price": "sale_price",
    "pricing__before-price": "regular_price",
    "head__unit-details": "size",
}


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _amount(value: str) -> float | None:
    candidates = [match for pattern in _PRICE_PATTERNS if (match := pattern.search(value))]
    if not candidates:
        return None
    match = min(candidates, key=lambda found: (found.start(), -(found.end() - found.start())))
    whole = re.sub(r"[\s\u00a0\u202f,]", "", match.group(1))
    return float(f"{whole}.{match.group(2)}")


def _package_size(value: str) -> tuple[float | None, str | None]:
    match = _SIZE_PATTERN.fullmatch(value)
    if not match:
        return None, None
    return float(match.group(1).replace(",", ".")), match.group(2).lower()


class _SearchPageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.products: list[Product] = []
        self.total: int | None = None
        self._page_text: list[str] = []
        self._tile: dict[str, object] | None = None
        self._stack: list[tuple[str, set[str], bool]] = []
        self._seen: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key: value or "" for key, value in attrs}
        if self.total is None and attributes.get("data-total-results", "").isdigit():
            self.total = int(attributes["data-total-results"])

        classes = set(attributes.get("class", "").split())
        if self._tile is None:
            code = attributes.get("data-product-code", "")
            if "default-product-tile" not in classes or not code:
                return
            self._tile = {
                "code": code,
                "name": attributes.get("data-product-name", ""),
                "sponsored": "sponsoredTile" in classes or "sponsored" in attributes.get("data-source-name", ""),
                "promo": False,
                "texts": {name: [] for name in _TEXT_CLASSES.values()},
                "preferred_href": "",
                "fallback_href": "",
            }
            self._stack = [(tag, classes, True)]
            return

        if "pricing__sale-price" in classes and "promo-price" in classes:
            self._tile["promo"] = True
        if tag == "a" and attributes.get("href"):
            href = attributes["href"]
            if "product-details-link" in classes:
                self._tile["preferred_href"] = href
            elif "/p/" in href and not self._tile["fallback_href"]:
                self._tile["fallback_href"] = href
        if tag not in _VOID_TAGS:
            self._stack.append((tag, classes, False))

    def handle_data(self, data: str) -> None:
        self._page_text.append(data)
        if self._tile is None:
            return
        texts = self._tile["texts"]
        for _, classes, _ in self._stack:
            for class_name, key in _TEXT_CLASSES.items():
                if class_name in classes:
                    texts[key].append(data)

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index][0] == tag:
                closed = self._stack[index:]
                self._stack = self._stack[:index]
                if any(is_tile for _, _, is_tile in closed):
                    self._finish_tile()
                return

    def close(self) -> None:
        super().close()
        if self.total is None:
            page_text = _clean(" ".join(self._page_text))
            match = _TOTAL_PATTERN.search(page_text) or _AUTOCOMPLETE_TOTAL_PATTERN.search(page_text)
            if match:
                self.total = int(re.sub(r"\D", "", match.group(1)))

    def _finish_tile(self) -> None:
        tile = self._tile
        self._tile = None
        if tile is None or tile["sponsored"]:
            return
        code, name = tile["code"], _clean(tile["name"])
        if not code or not name or code in self._seen:
            return
        self._seen.add(code)
        texts = tile["texts"]
        sale_text = _clean(" ".join(texts["sale_price"]))
        regular_text = _clean(" ".join(texts["regular_price"]))
        size = _clean(" ".join(texts["size"]))
        package_quantity, package_unit = _package_size(size)
        href = tile["preferred_href"] or tile["fallback_href"]
        self.products.append(
            Product(
                store="metro",
                external_id=code,
                name=name,
                url=f"{_BASE_URL}{href}" if href.startswith("/") else href or None,
                price=_amount(sale_text),
                regular_price=_amount(regular_text) if regular_text else None,
                package_quantity=package_quantity,
                package_unit=package_unit,
                on_sale=bool(regular_text or tile["promo"]),
            )
        )


def _parse_search_page(html: str) -> list[Product]:
    parser = _SearchPageParser()
    parser.feed(html)
    parser.close()
    if not parser.products and parser.total != 0:
        raise UnsupportedOperation(
            "Metro search response had no recognizable products or zero-result count; no empty result inferred"
        )
    return parser.products


class MetroAdapter:
    store = "metro"

    def search(self, query: str) -> list[Product]:
        if not query.strip():
            raise UnsupportedOperation("Metro product search requires a non-empty query")

        request = Request(
            f"{_BASE_URL}{_AUTOCOMPLETE_PATH}?{urlencode({'freeText': query, 'tabletMobile': 'false', 'previousSuggestion': ''})}",
            headers={
                "Accept-Language": "fr",
                "Accept": "*/*",
                "Content-Type": "application/json",
                "X-Requested-With": "XMLHttpRequest",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=20) as response:
                html = response.read().decode("utf-8")
        except HTTPError as exc:
            raise UnsupportedOperation(
                f"Metro public product search returned HTTP {exc.code}"
            ) from None
        except (TimeoutError, URLError, OSError) as exc:
            raise UnsupportedOperation(
                f"Metro public product search failed: {exc}"
            ) from None
        except UnicodeDecodeError as exc:
            raise UnsupportedOperation(
                f"Metro public product search returned invalid UTF-8: {exc}"
            ) from None

        return _parse_search_page(html)

    def get_product(self, product_id: str) -> Product:
        raise UnsupportedOperation("Metro product lookup is not supported by this adapter")

    def list_cart(self) -> list[CartLine]:
        raise UnsupportedOperation(
            "Metro cart access is not supported; no authenticated test session was provided"
        )

    def add_to_cart(self, product_id: str, quantity: int) -> None:
        raise UnsupportedOperation(
            "Metro cart mutation is not supported; no authenticated test session was provided"
        )

    def remove_from_cart(self, product_id: str) -> None:
        raise UnsupportedOperation(
            "Metro cart mutation is not supported; no authenticated test session was provided"
        )

    def verify(self) -> Mapping[str, object]:
        raise UnsupportedOperation(
            "Metro verification requires a live public search; cart/session verification is unavailable"
        )


metro_adapter = MetroAdapter()
register_adapter(metro_adapter)

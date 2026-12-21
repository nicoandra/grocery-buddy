import json
import sys
from unittest import TestCase
from unittest.mock import patch

import grocery.adapters as adapter_registry
from grocery.adapters import UnsupportedOperation, get_adapter
from grocery.models import Product


class JsonResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self):
        return json.dumps(self.payload).encode()


class HtmlResponse(JsonResponse):
    def read(self):
        return self.payload.encode()


class MetroAdapterTests(TestCase):
    @classmethod
    def setUpClass(cls):
        previous = adapter_registry._registry.pop("metro", None)
        try:
            module_name = "grocery.adapters.metro"
            if module_name in sys.modules:
                cls.adapter = sys.modules[module_name].metro_adapter
                adapter_registry._registry["metro"] = cls.adapter
            else:
                cls.adapter = get_adapter("metro")
        finally:
            adapter_registry._registry.pop("metro", None)
            if previous is not None:
                adapter_registry._registry["metro"] = previous

    def test_search_uses_upstream_autocomplete_post_and_parses_its_product_tile_shape(self):
        html = '''
        <main>
          <span>Produits (1)</span>
          <div class="default-product-tile" data-product-code="012345678901"
               data-product-name="Tomates Roma" data-product-brand="Metro"
               data-is-weighted="false">
            <span class="head__unit-details">454 g</span>
            <span class="pricing__sale-price">4,99 $ch.</span>
            <span class="pricing__before-price">5,99 $ch.</span>
            <span class="pricing__secondary-price">1,10 $ /100 g</span>
            <a class="product-details-link" href="/epicerie-en-ligne/p/012345678901">Details</a>
          </div>
        </main>
        '''
        with patch(
            "grocery.adapters.metro.urlopen",
            return_value=HtmlResponse(html),
        ) as request:
            products = self.adapter.search("tomates")

        self.assertEqual(
            products,
            [
                Product(
                    store="metro",
                    external_id="012345678901",
                    name="Tomates Roma",
                    url="https://www.metro.ca/epicerie-en-ligne/p/012345678901",
                    price=4.99,
                    regular_price=5.99,
                    package_quantity=454,
                    package_unit="g",
                    on_sale=True,
                )
            ],
        )
        http_request = request.call_args.args[0]
        self.assertEqual(
            http_request.full_url,
            "https://www.metro.ca/autocompleteSearchProducts?freeText=tomates&tabletMobile=false&previousSuggestion=",
        )
        self.assertEqual(http_request.get_method(), "POST")
        self.assertEqual(http_request.get_header("Accept-language"), "fr")
        self.assertEqual(http_request.get_header("Accept"), "*/*")
        self.assertEqual(http_request.get_header("Content-type"), "application/json")
        self.assertEqual(http_request.get_header("X-requested-with"), "XMLHttpRequest")

    def test_lazy_registration_and_unrecognized_document_fail_closed(self):
        payload = {
            "products": [
                {
                    "id": "metro-123",
                    "name": "Tomates rouges",
                    "price": 3.49,
                    "currency": "CAD",
                    "available": True,
                }
            ]
        }
        with patch("grocery.adapters.metro.urlopen", return_value=JsonResponse(payload)):
            with self.assertRaisesRegex(UnsupportedOperation, "no empty result inferred"):
                self.adapter.search("tomates")

        self.assertEqual(self.adapter.store, "metro")

    def test_public_search_errors_are_not_reported_as_empty_results(self):
        with patch(
            "grocery.adapters.metro.urlopen",
            side_effect=TimeoutError("timed out"),
        ):
            with self.assertRaisesRegex(UnsupportedOperation, "Metro.*search.*timed out"):
                self.adapter.search("tomates")

    def test_unrecognized_search_document_is_not_reported_as_empty_success(self):
        with patch(
            "grocery.adapters.metro.urlopen",
            return_value=JsonResponse({"products": []}),
        ):
            with self.assertRaisesRegex(UnsupportedOperation, "no empty result inferred"):
                self.adapter.search("tomates")

    def test_zero_result_count_is_a_valid_empty_search(self):
        with patch(
            "grocery.adapters.metro.urlopen",
            return_value=HtmlResponse('<main data-total-results="0"></main>'),
        ):
            self.assertEqual(self.adapter.search("tomates"), [])

    def test_autocomplete_zero_result_count_is_a_valid_empty_search(self):
        with patch(
            "grocery.adapters.metro.urlopen",
            return_value=HtmlResponse("<main>Produits (0)</main>"),
        ):
            self.assertEqual(self.adapter.search("tomates"), [])

    def test_unsupported_product_and_cart_operations_are_explicit(self):
        with self.assertRaisesRegex(UnsupportedOperation, "product.*not supported"):
            self.adapter.get_product("metro-123")
        with self.assertRaisesRegex(UnsupportedOperation, "cart.*not supported"):
            self.adapter.list_cart()
        with self.assertRaisesRegex(UnsupportedOperation, "cart.*not supported"):
            self.adapter.add_to_cart("metro-123", 1)
        with self.assertRaisesRegex(UnsupportedOperation, "cart.*not supported"):
            self.adapter.remove_from_cart("metro-123")

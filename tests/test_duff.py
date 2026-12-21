import json
from copy import deepcopy
from urllib.error import HTTPError
from unittest import TestCase
from unittest.mock import patch

from grocery.adapters import UnsupportedOperation, get_adapter
from grocery.adapters import duff


UCP_RESPONSE = {
    "jsonrpc": "2.0",
    "id": 1,
    "result": {
        "structuredContent": {
            "ucp": {"version": "2026-08-25", "status": "success"},
            "products": [
                {
                    "id": "gid://shopify/Product/9404509520111",
                    "handle": "tomate-rouge-locale",
                    "title": "Tomate rouge LOCALE",
                    "description": {"plain": "Tomates locales"},
                    "url": "https://chezduff.ca/products/tomate-rouge-locale",
                    "media": [
                        {
                            "type": "image",
                            "url": "https://cdn.chezduff.ca/tomate.jpg",
                        }
                    ],
                    "variants": [
                        {
                            "id": "gid://shopify/ProductVariant/49614929101039",
                            "title": "Tomate rouge LOCALE - 340 g",
                            "price": {"amount": 299, "currency": "CAD"},
                            "list_price": {"amount": 399, "currency": "CAD"},
                            "availability": {"available": True},
                            "url": "https://chezduff.ca/products/tomate-rouge-locale?variant=49614929101039",
                        }
                    ],
                }
            ],
        }
    },
}


class JsonResponse:
    status = 200

    def __init__(self, payload):
        self.body = json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def read(self):
        return self.body


class DuffAdapterTests(TestCase):
    def test_shared_registry_lazily_provides_duff_adapter(self):
        self.assertEqual(get_adapter("duff").store, "duff")

    def test_search_calls_scoped_ucp_catalog_and_parses_real_fields(self):
        with patch.object(
            duff, "urlopen", return_value=JsonResponse(UCP_RESPONSE)
        ) as open_request:
            results = get_adapter("duff").search("tomates")

        request = open_request.call_args.args[0]
        body = json.loads(request.data)
        self.assertEqual(request.full_url, "https://chezduff.myshopify.com/api/ucp/mcp")
        self.assertEqual(request.method, "POST")
        self.assertEqual(body["jsonrpc"], "2.0")
        self.assertEqual(body["method"], "tools/call")
        self.assertEqual(body["id"], 1)
        self.assertEqual(body["params"]["name"], "search_catalog")
        arguments = body["params"]["arguments"]
        self.assertEqual(
            arguments["meta"]["ucp-agent"]["profile"],
            "https://shopify.dev/ucp/agent-profiles/examples/2026-08-25/valid-with-capabilities.json",
        )
        self.assertEqual(arguments["catalog"]["query"], "tomates")
        self.assertEqual(
            arguments["catalog"]["context"],
            {
                "address_country": "CA",
                "address_region": "QC",
                "language": "fr-CA",
                "currency": "CAD",
            },
        )
        self.assertEqual(arguments["catalog"]["pagination"]["limit"], 3)

        self.assertEqual(len(results), 1)
        product = results[0]
        self.assertEqual(product.store, "duff")
        self.assertEqual(product.external_id, "gid://shopify/Product/9404509520111")
        self.assertEqual(
            product.variant_id, "gid://shopify/ProductVariant/49614929101039"
        )
        self.assertEqual(product.name, "Tomate rouge LOCALE - 340 g")
        self.assertEqual(
            product.url,
            "https://chezduff.ca/products/tomate-rouge-locale?variant=49614929101039",
        )
        self.assertEqual(product.image_url, "https://cdn.chezduff.ca/tomate.jpg")
        self.assertEqual(product.description, "Tomates locales")
        self.assertEqual(product.price, 2.99)
        self.assertEqual(product.regular_price, 3.99)
        self.assertEqual(product.currency, "CAD")
        self.assertTrue(product.available)
        self.assertTrue(product.on_sale)
        self.assertIsNone(product.package_quantity)
        self.assertIsNone(product.package_unit)
        self.assertIsNone(product.unit_price)
        self.assertIsNone(product.unit_price_unit)

    def test_product_lookup_uses_ucp_lookup_by_product_id(self):
        with patch.object(duff, "urlopen", return_value=JsonResponse(UCP_RESPONSE)) as open_request:
            product = get_adapter("duff").get_product("gid://shopify/Product/9404509520111")

        request = open_request.call_args.args[0]
        body = json.loads(request.data)
        self.assertEqual(body["params"]["name"], "lookup_catalog")
        self.assertEqual(
            body["params"]["arguments"]["catalog"]["ids"],
            ["gid://shopify/Product/9404509520111"],
        )
        self.assertEqual(product.external_id, "gid://shopify/Product/9404509520111")

    def test_search_rejects_malformed_mcp_response(self):
        malformed = {"jsonrpc": "2.0", "id": 1, "result": {"content": []}}
        with patch.object(duff, "urlopen", return_value=JsonResponse(malformed)):
            with self.assertRaisesRegex(UnsupportedOperation, "response"):
                get_adapter("duff").search("tomates")

    def test_variant_name_keeps_the_product_name_for_short_options(self):
        response = deepcopy(UCP_RESPONSE["result"]["structuredContent"])
        response["products"][0]["variants"][0]["title"] = "1"

        product = duff._products_from_catalog(response)[0]

        self.assertEqual(product.name, "Tomate rouge LOCALE - 1")

    def test_cart_add_returns_a_non_mutating_browser_handoff(self):
        handoff = get_adapter("duff").add_to_cart("51565388529903", 2)

        self.assertEqual(handoff["status"], "requires_browser")
        self.assertEqual(handoff["store"], "duff")
        self.assertEqual(handoff["variant_id"], "51565388529903")
        self.assertEqual(handoff["quantity"], 2)
        self.assertFalse(handoff["cart_mutated"])
        self.assertIn("/cart/add?id=51565388529903&quantity=2", handoff["url"])

    def test_cart_list_and_remove_are_truthfully_unsupported(self):
        adapter = get_adapter("duff")

        with self.assertRaisesRegex(UnsupportedOperation, "browser session"):
            adapter.list_cart()
        with self.assertRaisesRegex(UnsupportedOperation, "browser session"):
            adapter.remove_from_cart("51565388529903")

    def test_http_errors_are_not_reported_as_empty_results(self):
        failure = HTTPError(
            "https://chezduff.myshopify.com/api/ucp/mcp",
            429,
            "Too Many Requests",
            {},
            None,
        )

        with patch.object(duff, "urlopen", side_effect=failure):
            with self.assertRaisesRegex(UnsupportedOperation, "HTTP 429"):
                get_adapter("duff").search("tomates")

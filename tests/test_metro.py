import hashlib
import os
import sys
import types
from contextlib import contextmanager
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from grocery.adapters import UnsupportedOperation
from grocery.adapters.metro import MetroAdapter
from grocery.models import CartLine, Product


_TEST_COOKIE_FILE = "/dedicated-test/metro-cookies.json"
_TEST_COOKIE_CONTENTS = b"dedicated-test-session-fixture"


class ToolResult:
    def __init__(self, structured_content=None, is_error=False):
        self.structured_content = structured_content
        self.is_error = is_error


@contextmanager
def mock_mcp(
    result=None,
    *,
    cookie_path=_TEST_COOKIE_FILE,
    confirmed_cookie_path=None,
    path_is_file=True,
    call_error=None,
    cookie_contents=_TEST_COOKIE_CONTENTS,
    confirmed_cookie_sha256=None,
    call_results=None,
    cookie_contents_after_first_call=None,
):
    state = {"parameters": [], "calls": [], "lifecycle": [], "cookie_reads": []}
    cookie_state = {"contents": cookie_contents}
    call_index = 0

    class StdioServerParameters:
        def __init__(self, *, command, args, env):
            self.command = command
            self.args = args
            self.env = env
            state["parameters"].append(self)

    class Client:
        def __init__(self, parameters):
            self.parameters = parameters

        async def __aenter__(self):
            state["lifecycle"].append("entered")
            return self

        async def __aexit__(self, exc_type, exc_value, traceback):
            state["lifecycle"].append("exited")
            return False

        async def call_tool(self, name, arguments):
            nonlocal call_index
            state["calls"].append((name, arguments))
            if call_error:
                raise call_error
            response = call_results[call_index] if call_results is not None else result
            call_index += 1
            if call_index == 1 and cookie_contents_after_first_call is not None:
                cookie_state["contents"] = cookie_contents_after_first_call
            return response

    sdk = types.ModuleType("mcp")
    sdk.Client = Client
    sdk.StdioServerParameters = StdioServerParameters
    if confirmed_cookie_path is None:
        confirmed_cookie_path = cookie_path
    if confirmed_cookie_sha256 is None:
        confirmed_cookie_sha256 = hashlib.sha256(cookie_contents).hexdigest()
    environment = {
        "METRO_COOKIES_FILE": cookie_path,
        "METRO_TEST_SESSION_CONFIRMED_FOR": confirmed_cookie_path,
        "METRO_TEST_SESSION_CONFIRMED_SHA256": confirmed_cookie_sha256,
    }

    def read_cookie_file(path):
        state["cookie_reads"].append(path)
        return cookie_state["contents"]

    with (
        patch.dict(sys.modules, {"mcp": sdk}),
        patch.dict(os.environ, environment),
        patch.object(Path, "is_file", return_value=path_is_file),
        patch.object(Path, "read_bytes", new=read_cookie_file),
        patch("grocery.adapters.metro.urlopen", side_effect=AssertionError("live Metro request forbidden"), create=True),
    ):
        yield state


class MetroAdapterTests(TestCase):
    def setUp(self):
        self.adapter = MetroAdapter()

    def test_search_uses_structured_full_search_and_maps_explicit_fields(self):
        products = [
            {
                "code": "001234567890",
                "name": "Tomates Roma",
                "brand": "Metro",
                "size": "454 g",
                "price": "4.99",
                "regular_price": "5.99",
                "on_sale": True,
                "unit_price": "1,10 $ /100 g",
                "url": "https://www.metro.ca/p/001234567890",
            },
            {"code": "000000000002", "name": "Produit deux"},
            {"code": "000000000003", "name": "Produit trois"},
            {"code": "000000000004", "name": "Produit quatre"},
        ]
        response = ToolResult({"query": "tomates", "language": "fr", "page": 1, "total": 4, "products": products})

        with mock_mcp(response) as mcp:
            found = self.adapter.search("tomates")

        self.assertEqual(mcp["calls"], [("search_products", {"query": "tomates", "page": 1, "language": "fr"})])
        self.assertEqual(mcp["lifecycle"], ["entered", "exited"])
        self.assertEqual(len(found), 4)
        self.assertEqual(
            found[0],
            Product(
                store="metro",
                external_id="001234567890",
                name="Tomates Roma",
                url="https://www.metro.ca/p/001234567890",
                price=4.99,
                regular_price=5.99,
                currency="CAD",
                package_quantity=454,
                package_unit="g",
                unit_price=1.1,
                unit_price_unit="100 g",
                on_sale=True,
            ),
        )
        parameters = mcp["parameters"][0]
        self.assertEqual(parameters.args, ["-I", "-m", "metro_inc_mcp"])
        self.assertEqual(parameters.env, {
            "METRO_COOKIES_FILE": _TEST_COOKIE_FILE,
            "METRO_BANNER": "metro",
            "METRO_LANGUAGE": "fr",
        })
        self.assertNotIn("METRO_IMPERSONATE", parameters.env)
        self.assertNotIn("METRO_TEST_SESSION_CONFIRMED_SHA256", parameters.env)

    def test_unknown_and_weighted_product_fields_stay_null(self):
        response = ToolResult({
            "total": 2,
            "products": [
                {"code": "4011", "name": "Pommes", "size": "approx. 1 kg", "is_weighted": True, "available": True},
                {"code": "4012", "name": "Pommes", "size": "variable", "is_weighted": False},
            ],
        })
        with mock_mcp(response):
            found = self.adapter.search("pommes")

        self.assertEqual(len(found), 2)
        for product in found:
            self.assertIsNone(product.package_quantity)
            self.assertIsNone(product.package_unit)
            self.assertIsNone(product.available)
            self.assertIsNone(product.image_url)
            self.assertIsNone(product.description)
            self.assertIsNone(product.retrieved_at)

    def test_empty_search_requires_explicit_zero_and_rejects_ambiguous_content(self):
        with mock_mcp(ToolResult({"total": 0, "products": []})):
            self.assertEqual(self.adapter.search("tomates"), [])
        with mock_mcp(ToolResult(None)):
            with self.assertRaisesRegex(UnsupportedOperation, "structured"):
                self.adapter.search("tomates")

    def test_missing_or_unsafe_cookie_path_fails_before_client_creation(self):
        default_path = str(Path.home() / ".metro-inc-mcp" / "moiid-cookies.json")
        cases = (("", True), (_TEST_COOKIE_FILE, False), (default_path, True))
        for cookie_path, path_is_file in cases:
            with mock_mcp(ToolResult({"total": 0, "products": []}), cookie_path=cookie_path, path_is_file=path_is_file) as mcp:
                with self.assertRaisesRegex(UnsupportedOperation, "cookie"):
                    self.adapter.search("tomates")
            self.assertEqual(mcp["parameters"], [])
            self.assertEqual(mcp["lifecycle"], [])

    def test_normalized_default_cookie_alias_fails_before_client_creation(self):
        alias = "~/.metro-inc-mcp/unused/../moiid-cookies.json"
        with mock_mcp(ToolResult({"total": 0, "products": []}), cookie_path=alias) as mcp:
            with self.assertRaisesRegex(UnsupportedOperation, "upstream default cookie path"):
                self.adapter.search("tomates")
        self.assertEqual(mcp["parameters"], [])
        self.assertEqual(mcp["lifecycle"], [])

    def test_cookie_path_requires_explicit_path_bound_session_confirmation(self):
        for confirmation in ("", "/other-test-session/metro-cookies.json"):
            with self.subTest(confirmation=confirmation):
                with mock_mcp(
                    ToolResult({"total": 0, "products": []}),
                    confirmed_cookie_path=confirmation,
                ) as mcp:
                    with self.assertRaisesRegex(UnsupportedOperation, "METRO_TEST_SESSION_CONFIRMED_FOR"):
                        self.adapter.search("tomates")
                self.assertEqual(mcp["parameters"], [])
                self.assertEqual(mcp["lifecycle"], [])

    def test_cookie_file_replacement_fails_before_client_creation(self):
        original_contents = b'{"session":"dedicated-fixture"}'
        replacement_contents = b'{"session":"replacement-fixture"}'
        confirmed_sha256 = hashlib.sha256(original_contents).hexdigest()
        with mock_mcp(
            ToolResult({"total": 0, "products": []}),
            cookie_contents=replacement_contents,
            confirmed_cookie_sha256=confirmed_sha256,
        ) as mcp:
            with self.assertRaisesRegex(UnsupportedOperation, "METRO_TEST_SESSION_CONFIRMED_SHA256"):
                self.adapter.search("tomates")
        self.assertEqual(mcp["parameters"], [])
        self.assertEqual(mcp["lifecycle"], [])
        self.assertEqual(len(mcp["cookie_reads"]), 1)

    def test_missing_session_fingerprint_fails_before_reading_cookie_file(self):
        with mock_mcp(
            ToolResult({"total": 0, "products": []}),
            confirmed_cookie_sha256="",
        ) as mcp:
            with self.assertRaisesRegex(UnsupportedOperation, "METRO_TEST_SESSION_CONFIRMED_SHA256"):
                self.adapter.search("tomates")
        self.assertEqual(mcp["parameters"], [])
        self.assertEqual(mcp["lifecycle"], [])
        self.assertEqual(mcp["cookie_reads"], [])

    def test_malformed_session_fingerprint_fails_before_cookie_read_or_client_creation(self):
        fingerprints = ("A" * 64, "g" * 64, "a" * 63, "a" * 65)
        for fingerprint in fingerprints:
            with self.subTest(fingerprint=fingerprint):
                with mock_mcp(
                    ToolResult({"total": 0, "products": []}),
                    confirmed_cookie_sha256=fingerprint,
                ) as mcp:
                    with self.assertRaisesRegex(UnsupportedOperation, "METRO_TEST_SESSION_CONFIRMED_SHA256"):
                        self.adapter.search("tomates")
                self.assertEqual(mcp["cookie_reads"], [])
                self.assertEqual(mcp["parameters"], [])
                self.assertEqual(mcp["lifecycle"], [])

    def test_missing_optional_sdk_fails_without_starting_a_process(self):
        with (
            patch.dict(sys.modules, {"mcp": None}),
            patch.dict(
                os.environ,
                {
                    "METRO_COOKIES_FILE": _TEST_COOKIE_FILE,
                    "METRO_TEST_SESSION_CONFIRMED_FOR": _TEST_COOKIE_FILE,
                    "METRO_TEST_SESSION_CONFIRMED_SHA256": hashlib.sha256(_TEST_COOKIE_CONTENTS).hexdigest(),
                },
            ),
            patch.object(Path, "is_file", return_value=True),
            patch.object(Path, "read_bytes", return_value=_TEST_COOKIE_CONTENTS),
            patch("grocery.adapters.metro.urlopen", side_effect=AssertionError("live Metro request forbidden"), create=True),
        ):
            with self.assertRaisesRegex(UnsupportedOperation, "optional Metro dependencies"):
                self.adapter.search("tomates")

    def test_cart_list_maps_structured_lines_without_inventing_package_data(self):
        response = ToolResult({"lines": [{
            "code": "000123",
            "name": "Pommes en vrac",
            "size": "approx. 1 kg",
            "quantity": 2,
            "price": "3.49",
            "on_sale": False,
            "approximate": True,
            "available": False,
        }]})
        with mock_mcp(response) as mcp:
            lines = self.adapter.list_cart()

        self.assertEqual(mcp["calls"], [("view_cart", {"language": "fr"})])
        self.assertEqual(lines, [CartLine(
            product=Product(store="metro", external_id="000123", name="Pommes en vrac", price=3.49,
                            currency="CAD", available=False, on_sale=False),
            quantity=2,
        )])

    def test_find_stores_returns_validated_candidates_through_structured_tool(self):
        response = ToolResult({
            "postal_code": "G0L 3E0",
            "stores": [{"store_id": "274", "name": "Metro Plouffe Waterloo", "address": "4615 Rue Foster"}],
        })
        with mock_mcp(response) as mcp:
            found = self.adapter.find_stores("G0L 3E0")

        self.assertEqual(mcp["calls"], [("find_stores", {"postal_code": "G0L 3E0", "language": "fr"})])
        self.assertEqual(found, {
            "postal_code": "G0L 3E0",
            "stores": [{"store_id": "274", "name": "Metro Plouffe Waterloo", "address": "4615 Rue Foster"}],
        })

        with mock_mcp(ToolResult({"postal_code": "G0L 3E0", "stores": [{"store_id": "bad", "name": "Store"}]})):
            with self.assertRaisesRegex(UnsupportedOperation, "store id"):
                self.adapter.find_stores("G0L 3E0")

    def test_set_pickup_store_requires_exact_structured_confirmation(self):
        success = ToolResult({
            "store_id": "274",
            "store_name": "Metro Plouffe Waterloo",
            "service_type": "PICK_UP_IN_STORE",
            "store_changed": True,
            "timeslot": None,
        })
        with mock_mcp(success) as mcp:
            result = self.adapter.set_pickup_store("274", "G0L 3E0")

        self.assertEqual(mcp["calls"], [
            ("set_pickup_store", {"store_id": "274", "postal_code": "G0L 3E0"})
        ])
        self.assertEqual(result, {
            "store_id": "274",
            "store_name": "Metro Plouffe Waterloo",
            "service_type": "PICK_UP_IN_STORE",
            "store_changed": True,
            "timeslot": None,
        })

        with mock_mcp(ToolResult({"store_id": "275"})):
            with self.assertRaisesRegex(UnsupportedOperation, "did not confirm"):
                self.adapter.set_pickup_store("274", "G0L 3E0")

        for store_changed in (False, None):
            with self.subTest(store_changed=store_changed):
                response: dict[str, object] = {"store_id": "274"}
                if store_changed is not None:
                    response["store_changed"] = store_changed
                with mock_mcp(ToolResult(response)):
                    with self.assertRaisesRegex(UnsupportedOperation, "requested store change"):
                        self.adapter.set_pickup_store("274", "G0L 3E0")

        with mock_mcp(ToolResult({"store_id": "274"})) as mcp:
            with self.assertRaisesRegex(UnsupportedOperation, "store id"):
                self.adapter.set_pickup_store("bad", "G0L 3E0")
            self.assertEqual(mcp["parameters"], [])

    def test_set_pickup_store_rejects_changed_cookie_before_client_creation(self):
        confirmed = b'{"session":"confirmed"}'
        current = b'{"session":"changed"}'
        with mock_mcp(
            ToolResult({"store_id": "274"}),
            cookie_contents=current,
            confirmed_cookie_sha256=hashlib.sha256(confirmed).hexdigest(),
        ) as mcp:
            with self.assertRaisesRegex(UnsupportedOperation, "METRO_TEST_SESSION_CONFIRMED_SHA256"):
                self.adapter.set_pickup_store("274", "G0L 3E0")

        self.assertEqual(mcp["cookie_reads"], [Path(_TEST_COOKIE_FILE)])
        self.assertEqual(mcp["parameters"], [])
        self.assertEqual(mcp["calls"], [])
        self.assertEqual(mcp["lifecycle"], [])

    def test_add_requires_an_exact_structured_success(self):
        success = ToolResult({"added": [{
            "code": "000123", "status": "success", "requested_quantity": 2,
            "quantity_in_cart": 3, "available": True,
        }], "warnings": []})
        with mock_mcp(success) as mcp:
            self.assertIsNone(self.adapter.add_to_cart("000123", 2))
        self.assertEqual(mcp["calls"], [("add_to_cart", {"items": [{"product_code": "000123", "quantity": 2}]})])

        partial_results = [
            ToolResult({"added": [{"code": "000123", "status": "maxOrderQuantityExceeded", "requested_quantity": 2}]}),
            ToolResult({"added": [{"code": "000123", "status": "success", "requested_quantity": 1}]}),
            ToolResult({"added": [{"code": "000123", "status": "success", "requested_quantity": 2}], "warnings": ["out of stock"]}),
            ToolResult(None),
            ToolResult({"added": [{"code": "000123", "status": "success", "requested_quantity": 2}]}, is_error=True),
        ]
        for result in partial_results:
            with mock_mcp(result):
                with self.assertRaises(UnsupportedOperation):
                    self.adapter.add_to_cart("000123", 2)

    def test_remove_requires_structured_confirmation_and_uses_upstream_arguments(self):
        with mock_mcp(ToolResult({"removed_code": "000123", "item_count": 0, "cart_empty": True})) as mcp:
            self.assertIsNone(self.adapter.remove_from_cart("000123"))
        self.assertEqual(mcp["calls"], [("remove_from_cart", {"product_code": "000123"})])

        with mock_mcp(ToolResult({"removed_code": "000124"})):
            with self.assertRaises(UnsupportedOperation):
                self.adapter.remove_from_cart("000123")

    def test_product_lookup_remains_unsupported_without_starting_mcp(self):
        with mock_mcp(ToolResult({"unused": True})) as mcp:
            with self.assertRaisesRegex(UnsupportedOperation, "search.*product code"):
                self.adapter.get_product("000123")
        self.assertEqual(mcp["parameters"], [])

    def test_server_exception_is_safe_and_closes_the_client(self):
        with mock_mcp(call_error=RuntimeError("private server detail")) as mcp:
            with self.assertRaises(UnsupportedOperation) as raised:
                self.adapter.search("tomates")
        self.assertNotIn("private server detail", str(raised.exception))
        self.assertEqual(mcp["lifecycle"], ["entered", "exited"])

    def test_separate_tool_processes_reject_cookie_rotation_after_first_call(self):
        responses = [
            ToolResult({"favorites": []}),
            ToolResult({"page": 1, "total": 0, "products": []}),
        ]
        with mock_mcp(call_results=responses, cookie_contents_after_first_call=b"rotated-cookie-file") as mcp:
            self.adapter.view_favorites()
            with self.assertRaisesRegex(UnsupportedOperation, "does not match METRO_COOKIES_FILE"):
                self.adapter.view_purchased_products(1)

        self.assertEqual(len(mcp["parameters"]), 1)
        self.assertEqual(mcp["calls"], [("view_favorites", {"language": "fr"})])

    def test_monitor_snapshot_keeps_one_session_across_cookie_refresh(self):
        products = [
            {"code": "0001", "name": "Product 1"},
            {"code": "0002", "name": "Product 2"},
        ]
        responses = [
            ToolResult({"favorites": [], "note": "Favorites may be stale."}),
            ToolResult({"page": 1, "total": 2, "products": products[:1]}),
            ToolResult({"page": 2, "total": 2, "products": products[1:]}),
        ]

        with mock_mcp(call_results=responses, cookie_contents_after_first_call=b"rotated-cookie-file") as mcp:
            favorites, purchased, total, pages = self.adapter.view_monitor_snapshot()

        self.assertEqual(mcp["lifecycle"], ["entered", "exited"])
        self.assertEqual(mcp["cookie_reads"], [Path(_TEST_COOKIE_FILE)])
        self.assertEqual(mcp["calls"], [
            ("view_favorites", {"language": "fr"}),
            ("view_purchased_products", {"page": 1, "language": "fr"}),
            ("view_purchased_products", {"page": 2, "language": "fr"}),
        ])
        self.assertEqual(favorites["favorites"], [])
        self.assertEqual(purchased["products"], products)
        self.assertEqual((total, pages), (2, 2))

    def test_monitor_snapshot_accepts_empty_purchased_list(self):
        responses = [
            ToolResult({"favorites": [], "note": None}),
            ToolResult({"page": 1, "total": 0, "products": []}),
        ]
        with mock_mcp(call_results=responses) as mcp:
            favorites, purchased, total, pages = self.adapter.view_monitor_snapshot()

        self.assertEqual(favorites["favorites"], [])
        self.assertEqual(purchased["products"], [])
        self.assertEqual((total, pages), (0, 1))
        self.assertEqual(len(mcp["lifecycle"]), 2)

    def test_monitor_snapshot_rejects_incomplete_pagination(self):
        responses = [
            ToolResult({"favorites": []}),
            ToolResult({"page": 1, "total": 2, "products": [{"code": "0001", "name": "One"}]}),
            ToolResult({"page": 2, "total": 2, "products": []}),
        ]
        with mock_mcp(call_results=responses) as mcp:
            with self.assertRaisesRegex(UnsupportedOperation, "incomplete"):
                self.adapter.view_monitor_snapshot()

        self.assertEqual(len(mcp["calls"]), 3)
        self.assertEqual(mcp["lifecycle"], ["entered", "exited"])

    def test_monitor_snapshot_rejects_changed_total_between_pages(self):
        responses = [
            ToolResult({"favorites": []}),
            ToolResult({"page": 1, "total": 2, "products": [{"code": "0001", "name": "One"}]}),
            ToolResult({"page": 2, "total": 3, "products": [{"code": "0002", "name": "Two"}]}),
        ]
        with mock_mcp(call_results=responses) as mcp:
            with self.assertRaisesRegex(UnsupportedOperation, "total changed"):
                self.adapter.view_monitor_snapshot()

        self.assertEqual(len(mcp["calls"]), 3)

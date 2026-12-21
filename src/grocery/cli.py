import argparse
import json
import sys
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from grocery.adapters import STORES, UnsupportedOperation, get_adapter
from grocery.models import CartLine, Product


def _positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(
            "quantity must be a positive integer"
        ) from None
    if number < 1:
        raise argparse.ArgumentTypeError("quantity must be a positive integer")
    return number


def _add_json_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        default=argparse.SUPPRESS,
        help="write machine-readable JSON",
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="grocery",
        description="Shared grocery CLI; merchant adapters are loaded when available.",
    )
    parser.add_argument(
        "--json", dest="as_json", action="store_true", help="write JSON"
    )
    commands = parser.add_subparsers(dest="command", required=True)

    search = commands.add_parser("search", help="search products")
    search.add_argument("query")
    search.add_argument("--store", choices=STORES)
    _add_json_option(search)

    product = commands.add_parser("product", help="retrieve a product by merchant ID")
    product.add_argument("store", choices=STORES)
    product.add_argument("product_id")
    _add_json_option(product)

    cart = commands.add_parser("cart", help="inspect or change a merchant cart")
    cart_commands = cart.add_subparsers(dest="cart_command", required=True)
    cart_list = cart_commands.add_parser("list", help="list cart contents")
    cart_list.add_argument("store", choices=STORES)
    _add_json_option(cart_list)
    cart_add = cart_commands.add_parser("add", help="request a cart addition")
    cart_add.add_argument("store", choices=STORES)
    cart_add.add_argument("product_id")
    cart_add.add_argument("--qty", type=_positive_int, default=1)
    _add_json_option(cart_add)
    cart_remove = cart_commands.add_parser("remove", help="request a cart removal")
    cart_remove.add_argument("store", choices=STORES)
    cart_remove.add_argument("product_id")
    _add_json_option(cart_remove)

    store = commands.add_parser("store", help="find or set a Metro pickup store")
    store_commands = store.add_subparsers(dest="store_command", required=True)
    store_find = store_commands.add_parser("find", help="find nearby Metro pickup stores")
    store_find.add_argument("store", choices=("metro",))
    store_find.add_argument("--postal-code", required=True, help="Canadian postal code for the store search")
    _add_json_option(store_find)
    store_set = store_commands.add_parser(
        "set-pickup",
        help="set Metro pickup store (affects whole cart, may change prices, removes any booked timeslot)",
        description=(
            "Changes the pickup store for the whole cart; assortment and prices may change, and any booked "
            "timeslot will be removed. This command does not book a timeslot."
        ),
    )
    store_set.add_argument("store", choices=("metro",))
    store_set.add_argument("store_id", help="exact store ID returned by `grocery store find`")
    store_set.add_argument("--postal-code", required=True, help="Canadian postal code used to find the store")
    _add_json_option(store_set)

    verify = commands.add_parser("verify", help="request adapter verification")
    verify.add_argument("--store", choices=STORES)
    _add_json_option(verify)
    return parser


def _error_message(exc: Exception) -> str:
    return str(exc) or "the selected adapter does not support this operation"


def _combined(
    stores: Sequence[str], operation: Callable[[Any], Any], result_key: str
) -> tuple[dict[str, object], bool]:
    results = {}
    failed = False
    for store in stores:
        try:
            result = operation(get_adapter(store))
        except (UnsupportedOperation, NotImplementedError) as exc:
            results[store] = {"status": "error", "error": _error_message(exc)}
            failed = True
        else:
            results[store] = {"status": "ok", result_key: result}
    return results, failed


def _store_dispatch(args: argparse.Namespace) -> Any:
    adapter = get_adapter(args.store)
    if args.store_command == "find":
        return adapter.find_stores(args.postal_code)
    return adapter.set_pickup_store(args.store_id, args.postal_code)

def _dispatch(args: argparse.Namespace) -> tuple[Any, bool]:
    if args.command == "store":
        return _store_dispatch(args), False

    if args.command == "search":
        if args.store:
            return get_adapter(args.store).search(args.query), False
        return _combined(
            STORES, lambda adapter: adapter.search(args.query), "results"
        )

    if args.command == "product":
        return get_adapter(args.store).get_product(args.product_id), False

    if args.command == "cart":
        adapter = get_adapter(args.store)
        if args.cart_command == "list":
            return adapter.list_cart(), False
        if args.cart_command == "add":
            handoff = adapter.add_to_cart(args.product_id, args.qty)
            if handoff is not None:
                return handoff, False
            return {
                "store": args.store,
                "operation": "cart_add",
                "product_id": args.product_id,
                "quantity": args.qty,
                "status": "completed",
                "cart_mutated": True,
            }, False
        adapter.remove_from_cart(args.product_id)
        return {
            "store": args.store,
            "operation": "cart_remove",
            "product_id": args.product_id,
        }, False

    if args.store:
        return get_adapter(args.store).verify(), False
    return _combined(STORES, lambda adapter: adapter.verify(), "result")


def _json_value(value: Any) -> Any:
    if isinstance(value, CartLine):
        return value.to_dict()
    if isinstance(value, Product):
        return value.to_dict()
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_json_value(item) for item in value]
    return value


def _human_value(value: Any) -> str:
    if isinstance(value, CartLine):
        return f"{_human_value(value.product)} (quantity: {value.quantity})"
    if isinstance(value, Product):
        name = value.name or "Unnamed product"
        identifier = value.external_id or "no product ID"
        if value.price is None:
            price = "price unknown"
        else:
            currency = f"{value.currency} " if value.currency else ""
            price = f"{currency}{value.price:g}"
        if value.available is True:
            availability = "available"
        elif value.available is False:
            availability = "unavailable"
        else:
            availability = "availability unknown"
        return f"- {name} [{value.store}:{identifier}] — {price}; {availability}"
    if isinstance(value, Mapping):
        operation = value.get("operation")
        if (
            operation == "cart_add"
            and value.get("cart_mutated") is True
            and all(key in value for key in ("product_id", "store", "quantity"))
        ):
            return (
                f"Cart add completed for {value['product_id']} on {value['store']} "
                f"(quantity {value['quantity']})."
            )
        if operation == "cart_remove":
            return f"Cart remove dispatched to {value['store']} for {value['product_id']}."
        return "\n".join(f"{key}: {_human_value(item)}" for key, item in value.items())
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return "\n".join(_human_value(item) for item in value) if value else "No results."
    return str(value)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        result, partial = _dispatch(args)
    except (UnsupportedOperation, NotImplementedError) as exc:
        print(f"error: {_error_message(exc)}", file=sys.stderr)
        return 2

    if args.as_json:
        print(json.dumps(_json_value(result), ensure_ascii=False, indent=2))
    else:
        print(_human_value(result))
    return 2 if partial else 0


if __name__ == "__main__":
    raise SystemExit(main())

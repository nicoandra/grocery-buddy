# Grocery integration POC

**Outcome:** Chez Duff's public catalog search and product lookup work through the CLI. Metro's two tested documented no-login search routes returned HTTP 403, so Metro needs further investigation. The CLI does not perform cart mutations or checkout; see [`FEASIBILITY.md`](FEASIBILITY.md) for the evidence-based capability matrix.

## Quick path

From the project root, use `uv` (Python 3.11+):

```sh
uv run grocery search "tomates" --store duff --json
uv run grocery product duff 'gid://shopify/Product/9404509520111' --json
```

The live sample returned `Tomate rouge LOCALE`, product `9404509520111`, variant `49614929101039`, CAD $2.99, `available=true`, plus product and image URLs. Prices and availability are observations at retrieval time, not guarantees. Unverified fields remain null.

To request a handoff for the live `Tomate rouge - Petite` variant `51565388529903`:

```sh
uv run grocery cart add duff 'gid://shopify/ProductVariant/51565388529903' --qty 1 --json
```

This returns `requires_browser`, a variant-specific `/cart/add` URL, and `cart_mutated:false`. It does **not** add the item from the CLI. The handoff URL from this latest CLI result was not opened. Duff cart listing/removal are unsupported by the CLI because it does not access browser cookies or cart tokens. Metro cart operations were not tested without a dedicated test session.

## Local setup and tests

With `uv`, the commands above run the project entry point. Without `uv`, install the editable package in a local virtual environment:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install 'pytest>=8' -e .
.venv/bin/grocery --help
.venv/bin/python -m pytest -q
```

The CLI also supports `search`, `product`, `cart list`, `cart add`, `cart remove`, and `verify`, with JSON output via `--json`. Combined searches preserve successful per-store results and report store errors; an unavailable store does not erase another store's results.

## What this POC does and does not prove

- **Chez Duff:** 11 bounded live UCP catalog queries returned results, including accented and unaccented egg searches. The CLI also returned five tomato variant rows across three products. Product lookup returned live IDs, CAD price, availability, direct URL, and image URL. Some product names include sizes, but normalized package quantity/unit is not established.
- **Metro:** the documented `search_products` full-search GET and `quick_search` autocomplete POST each returned HTTP 403 through ordinary standard-library requests. No live product was returned. This is a blocker for the tested POC route, not proof that all Metro integration is impossible.
- **Cart boundary:** isolated Duff UCP/browser operations demonstrated anonymous cart operations and same-session preservation/restoration. They do not prove access to a normal user browser session or CLI cart mutation. A Shopify permalink can replace rather than merge existing cart contents. No personal browser/profile or cart was used.
- **Safety:** there is no checkout or payment command. No order, payment, or personal-cart action was performed.

See [`FEASIBILITY.md`](FEASIBILITY.md) for all 18 capability statuses per merchant and cited evidence; [`PROGRESS.md`](PROGRESS.md) for work-unit commits, test results, blockers, and next steps.

# Grocery integration POC

**Outcome:** Chez Duff's public catalog search and product lookup work through the CLI. Metro now has an offline-only structured MCP client pinned to upstream commit `49e081dd6022dc544549af6217c9a65017fc44fc`; its subprocess lifecycle and result mapping are mock-tested, not live-verified. Metro's public search remains unverified after two HTTP 403 responses. A dedicated test session and isolated cart are provisioned; read-only cart listing is now verified, while cart mutations remain untested. The CLI does not perform checkout; see [`FEASIBILITY.md`](FEASIBILITY.md) for the evidence-based capability matrix.

## Quick path

After `make install` from the project root (Python 3.11+), use the local CLI:

```sh
.venv/bin/grocery search "tomates" --store duff --json
.venv/bin/grocery product duff 'gid://shopify/Product/9404509520111' --json
```

The live sample returned `Tomate rouge LOCALE`, product `9404509520111`, variant `49614929101039`, CAD $2.99, `available=true`, plus product and image URLs. Prices and availability are observations at retrieval time, not guarantees. Unverified fields remain null.

To request a handoff for the live `Tomate rouge - Petite` variant `51565388529903`:

```sh
.venv/bin/grocery cart add duff 'gid://shopify/ProductVariant/51565388529903' --qty 1 --json
```

This returns `requires_browser`, a variant-specific `/cart/add` URL, and `cart_mutated:false`. It does **not** add the item from the CLI. The handoff URL from this latest CLI result was not opened. Duff cart listing/removal are unsupported by the CLI because it does not access browser cookies or cart tokens. Metro's read-only cart listing is verified. The one add attempt returned HTTP 409 because no pickup store was selected; no successful cart mutation was confirmed, and remove/quantity remain untested.

## Local setup and tests

From the project root, `make install` creates or reuses `.venv` and installs the editable POC with its optional Metro MCP extra using pip; `uv` is not required. The equivalent manual install is:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[metro]'
```

To run tests, install pytest and invoke the suite:

```sh
.venv/bin/python -m pip install 'pytest>=8'
.venv/bin/python -m pytest -q
```

The CLI also supports `search`, `product`, `cart list`, `cart add`, `cart remove`, `store find`, `store set-pickup`, and `verify`, with JSON output via `--json`. Combined searches preserve successful per-store results and report store errors; an unavailable store does not erase another store's results.

## Metro dedicated-test setup (operator-run; live validation pending)

The `metro` optional extra contains the official MCP Python SDK v2.3.0 and the upstream server pinned to the commit above, including its `login` extra (`playwright`). The base project remains installable without this extra. Only after a dedicated Metro test account/session and isolated test cart are provisioned, choose a dedicated cookie-file path that is not the upstream default or a personal session, then set the environment and run the upstream login flow:

```sh
export METRO_COOKIES_FILE="<dedicated-test-cookie-file-path>"
export METRO_BANNER=metro
export METRO_LANGUAGE=fr
.venv/bin/metro-inc-mcp login --banner metro --cookies-file "$METRO_COOKIES_FILE"

# Only after confirming the dedicated test session:
export METRO_TEST_SESSION_CONFIRMED_FOR="$METRO_COOKIES_FILE"
export METRO_TEST_SESSION_CONFIRMED_SHA256="$(shasum -a 256 "$METRO_COOKIES_FILE" | awk '{print $1}')"
```

After login and explicit session confirmation, use the read-only `.venv/bin/grocery cart list metro --json` command to check the dedicated session. Do not retry the two public search routes that returned HTTP 403 or use the MCP search call to work around them. The adapter refuses to spawn MCP if the cookie path is missing, blank, nonexistent, or resolves to the upstream default (including normalized aliases). It requires `METRO_TEST_SESSION_CONFIRMED_FOR` to resolve to that exact path and `METRO_TEST_SESSION_CONFIRMED_SHA256` to match the file's lowercase SHA-256; missing, malformed, or changed fingerprints fail before client creation. Generate the fingerprint only after confirming the file contains the dedicated test session. The fingerprint is not passed to the child. The pinned module is launched with Python isolated mode (`-I`) so the caller's working directory cannot shadow the trusted installation. Stop on any CAPTCHA, MFA, or access-control denial; do not retry or tune impersonation to get around a challenge. The `metro-inc-mcp --help` probe did not display help: without `METRO_BANNER` it failed during import; with `METRO_BANNER=metro` it exited 0 with no output. Source inspection shows `--help` is unhandled and the command likely started the stdio server; the output does not establish its runtime duration or whether a tool ran. The upstream server's startup itself does not read the cookie file or contact Metro; the adapter hashes the confirmed file before launching it. The operator completed dedicated login and a read-only cart-list call returned three structured lines. The authorized add attempt for code `4022` returned HTTP 409 because no pickup store was selected; no add success was confirmed. The CLI now exposes store discovery and explicit pickup-store selection, but neither has been exercised live. The upstream may refresh the cookie file, so recalculate the SHA-256 guard before each next invocation.

## Metro pickup-store selection

Find nearby pickup locations using a Canadian postal code:

```sh
.venv/bin/grocery store find metro --postal-code "J0E 2N0" --json
```

After reviewing the returned `store_id`, set the pickup store explicitly:

```sh
.venv/bin/grocery store set-pickup metro <store-id> --postal-code "J0E 2N0" --json
```

`store find` is read-only. `store set-pickup` changes the store for the whole cart, may change assortment and prices, and removes any booked timeslot; it does not book a timeslot. Both commands use the dedicated-session fingerprint guard. The set command errors unless Metro explicitly confirms the requested store change; if confirmation is false or missing, inspect the cart and do not retry blindly. Do not run the set command until the intended store is selected; recompute the cookie-file SHA-256 before each call if the upstream refreshed the file.

## What this POC does and does not prove

- **Chez Duff:** 11 bounded live UCP catalog queries returned results, including accented and unaccented egg searches. The CLI also returned five tomato variant rows across three products. Product lookup returned live IDs, CAD price, availability, direct URL, and image URL. Some product names include sizes, but normalized package quantity/unit is not established.
- **Metro:** the documented `search_products` full-search GET and `quick_search` autocomplete POST each returned HTTP 403 through ordinary standard-library requests. The new pinned MCP client calls structured `quick_search`/cart tools, but only mocked offline tests were run; no live product or cart result was returned. The previous denial remains evidence for those tested routes, not proof that all Metro integration is impossible.
- **Cart boundary:** isolated Duff UCP/browser operations demonstrated anonymous cart operations and same-session preservation/restoration. They do not prove access to a normal user browser session or CLI cart mutation. A Shopify permalink can replace rather than merge existing cart contents. No personal browser/profile or cart was used.
- **Safety:** there is no checkout or payment command. No order, payment, or personal-cart action was performed.

See [`FEASIBILITY.md`](FEASIBILITY.md) for all 18 capability statuses per merchant and cited evidence; [`PROGRESS.md`](PROGRESS.md) for work-unit commits, test results, blockers, and next steps.

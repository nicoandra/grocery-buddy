# Grocery integration POC

**Outcome:** Chez Duff's public catalog search and product lookup work through the CLI. Metro now uses the pinned structured MCP `search_products` full-search tool (page 1) and returns every product in that response page; its subprocess lifecycle and result mapping are mock-tested, not live-verified. Earlier ordinary requests to Metro's documented no-login full-search and autocomplete routes each returned HTTP 403. A dedicated test session and isolated cart are provisioned; read-only cart listing is verified. The user reports selecting store 22 and slot 15967105, then adding code `068100896343` through the browser and MCP; the user confirmed its quantity is 2. The user also reports that an earlier CLI search returned code `4022`, which Metro's website search did not find; the exact original query/output is not preserved. The earlier `4022` add attempt returned HTTP 409 before store selection, so it does not establish that the code is invalid. The CLI does not perform checkout; see [`FEASIBILITY.md`](FEASIBILITY.md) for the evidence-based capability matrix.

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

This returns `requires_browser`, a variant-specific `/cart/add` URL, and `cart_mutated:false`. It does **not** add the item from the CLI. The handoff URL from this latest CLI result was not opened. Duff cart listing/removal are unsupported by the CLI because it does not access browser cookies or cart tokens. Metro's read-only cart listing is verified. The earlier add attempt for `4022` returned HTTP 409 before a pickup store was selected. After store/slot setup, the user reports browser and MCP adds for valid code `068100896343` succeeded and confirmed quantity 2; there has been no fresh full-cart read after those adds. Remove/quantity operations remain untested.

## Local setup and tests

From the project root, `make install` creates or reuses `.venv` and installs the editable POC with its optional Metro MCP extra using pip; `uv` is not required. The equivalent manual install is:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[metro]'
```

To run tests, install pytest once and use the Make targets:

```sh
make test-deps
make test
```

Use `make test-storage` for the focused SQLite suite.

The CLI also supports `search`, `product`, `cart list`, `cart add`, `cart remove`, `store find`, `store set-pickup`, and `verify`, with JSON output via `--json`. Human-readable search output shows available normalized details such as descriptions, package size, unit price, regular price/sale status, variant IDs, and product/image URLs; absent fields are omitted and availability remains unknown unless the merchant provides it. JSON continues to expose the normalized fields, including nulls. Combined searches preserve successful per-store results and report store errors; an unavailable store does not erase another store's results.

## Metro monitor storage

From the project root, use these targets to verify and try the local storage layer:

```sh
make test
make test-storage
make check-metro-fixtures
make monitor-seed-fixtures
make monitor-list
make monitor-history PRODUCT_CODE='your-metro-product-code'
make monitor-refresh
```

`monitor-seed-fixtures` creates `.local/metro-monitor.sqlite3` by default from the captured MCP fixtures only, using their capture timestamp; it makes no live Metro calls and refuses to seed an existing database. Set `DB_PATH=...` to use another file. `monitor-refresh` makes user-invoked, read-only calls to Metro's favorites and paginated purchased-products tools, then appends their current prices with one UTC observation timestamp. It requires the dedicated-session environment and fresh SHA-256 confirmation described below, does not mutate cart or favorites, and does not retry failed calls. Purchased-product results carry today's prices, not the prices paid on past orders. The command is offline-tested but has not been run against Metro in this change. There is no scheduler; run `make monitor-refresh` when you want a new observation.

## Metro dedicated-test setup and evidence (operator-run)

The `metro` optional extra contains the official MCP Python SDK v2.3.0 and the upstream server pinned to the commit above, including its `login` extra (`playwright`). The base project remains installable without this extra. Only after a dedicated Metro test account/session and isolated test cart are provisioned, choose a dedicated cookie-file path that is not the upstream default or a personal session. The profile-aware target opens ordinary Chrome with a user-selected persistent profile; you handle login and CAPTCHA, and Chrome may autofill values saved through its own Password Manager. The wrapper does not type or inspect credentials. After login, the pinned upstream flow captures the cookies into the same dedicated cookie file and runs its silent-login check. Keep the profile directory outside the repository and do not share or commit it.

```sh
export METRO_COOKIES_FILE="<dedicated-test-cookie-file-path>"
export METRO_BANNER=metro
export METRO_LANGUAGE=fr
PROFILE_DIR="$HOME/Library/Application Support/Metro Grocery Profile" make metro-login-profile

# Only after confirming the dedicated test session:
export METRO_TEST_SESSION_CONFIRMED_FOR="$METRO_COOKIES_FILE"
export METRO_TEST_SESSION_CONFIRMED_SHA256="$(shasum -a 256 "$METRO_COOKIES_FILE" | awk '{print $1}')"
```

After login and explicit session confirmation, use the read-only `.venv/bin/grocery cart list metro --json` command to check the dedicated session. Do not retry the two direct public routes that returned HTTP 403. The adapter now targets the pinned MCP full-search tool, but that tool path remains mock-tested only; no live MCP search call was made during this update. The adapter refuses to spawn MCP if the cookie path is missing, blank, nonexistent, or resolves to the upstream default (including normalized aliases). It requires `METRO_TEST_SESSION_CONFIRMED_FOR` to resolve to that exact path and `METRO_TEST_SESSION_CONFIRMED_SHA256` to match the file's lowercase SHA-256; missing, malformed, or changed fingerprints fail before client creation. Generate the fingerprint only after confirming the file contains the dedicated test session. The fingerprint is not passed to the child. The pinned module is launched with Python isolated mode (`-I`) so the caller's working directory cannot shadow the trusted installation. Stop on any CAPTCHA, MFA, or access-control denial; do not retry or tune impersonation to get around a challenge. The `metro-inc-mcp --help` probe did not display help: without `METRO_BANNER` it failed during import; with `METRO_BANNER=metro` it exited 0 with no output. Source inspection shows `--help` is unhandled and the command likely started the stdio server; the output does not establish its runtime duration or whether a tool ran. The upstream server's startup itself does not read the cookie file or contact Metro; the adapter hashes the confirmed file before launching it. The user confirmed dedicated login and a read-only cart-list call returned three structured lines. The user later reports store 22 and slot 15967105 were selected, and code `068100896343` was added through browser and MCP with quantity 2; no fresh full-cart read followed. The earlier `4022` CLI-search provenance is user-reported and its exact output is not preserved; browser search for `4022` found no result. Store discovery/selection and full Metro search remain mock-tested in this CLI; no live search or store call was made during this update. The upstream may refresh the cookie file. Recalculate the SHA-256 guard before each `make monitor-refresh` run; the command checks it before every MCP tool invocation and stops without retry or recording observations if the file changes during a multi-page refresh.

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
- **Metro:** the documented `search_products` full-search GET and `quick_search` autocomplete POST each returned HTTP 403 through ordinary standard-library requests. The pinned MCP client now calls structured `search_products` page 1 and maps all returned products, but only mocked offline tests were run; no live search result was returned. The prior denial remains evidence for the tested direct routes, not proof that all Metro integration is impossible. The user reports store 22/slot 15967105 setup and successful browser/MCP adds of code `068100896343` with quantity 2. The earlier `4022` result is user-reported, its original query/output is not preserved, and browser search found no product for it.
- **Cart boundary:** isolated Duff UCP/browser operations demonstrated anonymous cart operations and same-session preservation/restoration. They do not prove access to a normal user browser session or CLI cart mutation. A Shopify permalink can replace rather than merge existing cart contents. Metro's reported valid-code adds are limited to the dedicated test cart and user-confirmed quantity; no further mutation or post-add full-cart read was made. No personal browser/profile or cart was used.
- **Safety:** there is no checkout or payment command. No order, payment, or personal-cart action was performed.

See [`FEASIBILITY.md`](FEASIBILITY.md) for all 18 capability statuses per merchant and cited evidence; [`PROGRESS.md`](PROGRESS.md) for work-unit commits, test results, blockers, and next steps.

# Grocery integration POC

**Current state:** Chez Duff's public catalog search and product lookup work through the CLI. Metro's adapter calls the pinned MCP `search_products` tool for page 1 and maps returned products. One live page-1 query for “Cinnamon Toast Crunch” captured 13 results, including `065633132115`; see the [raw MCP fixture](tests/fixtures/metro_mcp/search_products.cinnamon-toast-crunch.fr.json). The normalized CLI output returned that code but omitted offer text and unit-price detail (`price_text`: “2 / 9,00 $”; `unit_price`: “ou 6,99 $ ch. 1,27 $ /100 g”). This single query/page does not establish general or full search support; pickup-store discovery and selection remain mock-tested. A read-only Metro cart listing was observed.

**Verification boundary:** Prices and availability are retrieval-time observations, not guarantees. Duff's `cart add` returns a browser handoff (`cart_mutated:false`), not a CLI cart mutation; the CLI does not perform checkout. See [FEASIBILITY.md](FEASIBILITY.md) for capability evidence and [PROGRESS.md](PROGRESS.md) for validation and milestone history.

## Find what you need

- **Search or inspect a product:** [Quick path](#quick-path).
- **Install and test the CLI:** [Local setup and tests](#local-setup-and-tests).
- **Seed, inspect, or refresh Metro monitor data:** [Metro monitor storage](#metro-monitor-storage).
- **Browse saved monitor data:** [Local product explorer UI](#local-product-explorer-ui).
- **Set up the dedicated Metro session or choose a pickup store:** [Metro dedicated-test setup](#metro-dedicated-test-setup) and [Metro pickup-store selection](#metro-pickup-store-selection).
- **Review capability evidence or test history:** [FEASIBILITY.md](FEASIBILITY.md) and [PROGRESS.md](PROGRESS.md).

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

The CLI also supports `search`, `product`, `cart list`, `cart add`, `cart remove`, `wishlist add`, `store find`, `store set-pickup`, and `verify`, with JSON output via `--json`. Human-readable search output shows available normalized details such as descriptions, package size, unit price, regular price/sale status, variant IDs, and product/image URLs; absent fields are omitted and availability remains unknown unless the merchant provides it. JSON continues to expose the normalized fields, including nulls. Combined searches preserve successful per-store results and report store errors; an unavailable store does not erase another store's results.

Add or update an item in the **existing local wishlist** with explicit minimum quantity and order mode:

```sh
.venv/bin/grocery wishlist add metro 00123 --min-qty 3 --order next-order
.venv/bin/grocery wishlist add metro 00123 --min-qty 3 --order when-in-a-deal --json
```

Both `--min-qty` and `--order` are required; there are no implicit quantity or order defaults. `--min-qty` is the minimum desired unit count saved as the wishlist quantity. `next-order` stores `add_now`, which is ready immediately but does not move the item to the simulated cart; that remains a separate manual local action. `when-in-a-deal` stores `when_convenient` and waits for any current matching rule, including a qualifying history-drop rule. The command reuses saved rule defaults only for the exact store/product-code identity and never invents thresholds; if none exist, the item keeps the existing empty rule set. Product codes are passed and stored as strings, so leading zeroes are preserved. `--db PATH` selects the local SQLite file; the default is `.local/metro-monitor.sqlite3`, matching the wishlist API and the Makefile's default `DB_PATH`. This command writes only to local wishlist storage and never invokes the merchant adapter; it is distinct from `cart add`.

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

`monitor-seed-fixtures` creates `.local/metro-monitor.sqlite3` from captured MCP fixtures using their capture timestamp; it makes no live Metro calls and refuses to seed an existing database. Set `DB_PATH=...` to use another file. `monitor-refresh` is a user-invoked, read-only snapshot of Metro favorites and paginated purchased products; it appends current prices at one UTC timestamp. It runs without an interactive confirmation prompt, computes the cookie-file SHA-256 locally for that invocation, and uses one MCP session for the complete snapshot. It does not mutate cart or favorites or retry failed calls. Purchased-product results show today's prices, not historical paid prices. This command is offline-tested and has not been run against Metro in this change. There is no scheduler; run `make monitor-refresh` when you want a new observation.

## Local product explorer UI

The Product Explorer reads the loopback read-only monitor API and uses the separate local wishlist API for explicit wishlist and offer writes. It does not refresh Metro data, write through the monitor API, or call retailers. With Node.js 22.13+ and an existing local monitor database, start these in separate terminals:

```sh
make monitor-api
make wishlist-api
npm --prefix web run dev
```

The monitor API listens at `http://127.0.0.1:8765`; the wishlist API listens at `http://127.0.0.1:8766`. Both allow the dev UI origin `http://127.0.0.1:5173`. Open `http://127.0.0.1:5173/product-explorer`. `make monitor-api` remains a foreground command and creates the project-local `.local/monitor-api-control.sock` with owner-only permissions. In another terminal, use `make monitor-api-stop` to send the exact local shutdown request and receive its acknowledgement; it never looks up or signals a PID and does not identify a server by TCP port. The stop target works only for API instances started with the managed `make monitor-api` target. An already-running instance without this control socket is left untouched. To populate an empty local database, use `make monitor-seed-fixtures`; `make monitor-refresh` remains a separate, explicit user-invoked operation.

### Local wishlist and offer API (T3a)

The Python wishlist boundary is a separate foreground service; it does not change the monitor API, which remains GET/HEAD-only. Start it against the same local SQLite file with:

```sh
make wishlist-api
```

It binds only to `http://127.0.0.1:8766`; the command uses `DB_PATH` and can be run alongside `make monitor-api`. See `.venv/bin/python -m grocery.wishlist_api --help` for command help. T3b uses this boundary for explicit UI actions; monitor reads still use the unchanged GET/HEAD-only API. In Product Explorer, the Metro store key is `metro` and product codes remain strings. Add/edit/remove wishlist actions are separate from read-only monitor favorites; “add now” is immediately ready, while “add when convenient” uses three independently enabled OR rules. Local offers show the derived intended quantity before save and distinguish the newest-observation batch from historical batches. T6 provides an explicit local simulated-cart API; its Product Explorer cart UI is reserved for T7. No retailer call is made.

The exact public routes are:

- `GET /api/wishlist` lists exact `(store, product_code)` identities, saved rules/quantity, all local offer batches, the newest stored monitor observation and linked current batch (if any), and current readiness.
- `PUT /api/wishlist` explicitly adds or updates one item. The JSON object requires `store`, string `product_code`, positive integer `desired_quantity`, `mode` (`add_now` or `when_convenient`), and `rules`. Each rule has a `method` (`target_total`, `savings`, or `history_drop`), optional boolean `enabled`, and exactly one threshold: integer `threshold_minor` with uppercase three-letter `currency`, or decimal-string `threshold_percent` without a currency.
- `DELETE /api/wishlist/{store}/{product_code}` explicitly removes only that exact identity. URL-encode each path segment (for example, product codes containing `/`) without changing the saved string.
- `GET /api/wishlist/{store}/{product_code}/rules` returns the latest saved conditional rule set for that exact identity, including after its active wishlist item is removed; it returns `{"rules": null}` when no saved defaults exist and `{"rules": []}` when an empty rule set was explicitly saved.
- `POST /api/wishlist/{store}/{product_code}/offers` accepts `{"observation_id": 42, "offers": [{"minimum_quantity": 3, "offer_total_quantity": 3, "offer_total_minor": 900, "single_unit_baseline_minor": 400, "currency": "CAD"}]}` and saves one non-empty batch for the exact observation. The total quantity must equal the quantity derived from the saved wishlist quantity and offer minimum.
- `GET /api/wishlist/alerts` lists persisted ready-alert history.
- `GET /api/simulated-cart` lists persisted local simulated-cart items, including both `desired_quantity` and `effective_quantity`.
- `POST /api/wishlist/{store}/{product_code}/simulated-cart` re-evaluates readiness from local wishlist, rule, offer, and monitor state, then atomically persists and removes only a ready item. A waiting item returns HTTP 409 `{"error":"wishlist_item_not_ready"}`. With one effective quantity, send no body. If matching current offers imply different quantities, the API returns HTTP 409 `{"error":"quantity_choice_required","eligible_quantities":[...]}` without changing the wishlist or cart; confirm one by sending `{"effective_quantity": n}`. Invalid choices are rejected without mutation. If the observation or current offer batch changes before the write transaction, it returns HTTP 409 `{"error":"readiness_changed"}` without moving the item. A different pre-existing cart record returns HTTP 409 `{"error":"simulated_cart_item_exists"}` and preserves both records. A successful response returns the exact identity and both quantities. Repeating a completed move with no active wishlist item returns its existing cart item.

A wishlist or alert-list GET evaluates active wishlist items through `WishlistRuleService`. A current match is persisted as an alert during that evaluation; the store deduplicates by exact identity, rule key, and monitor observation, so repeating the GET does not create duplicate alerts. Readiness is recalculated from the newest stored observation for that exact identity. The simulated-cart action also recalculates readiness but does not persist alerts before a valid quantity choice. Offer batches stay historical, and only a batch linked to that newest observation is current evidence for target-total/savings rules; history-drop uses monitor observations. Alert history is retained when later evaluations are no longer ready.

Body-bearing JSON writes (`PUT`, offer `POST`, and simulated-cart `POST` with a quantity choice) require `application/json` and bodies no larger than 64 KiB; `DELETE` and an unambiguous simulated-cart `POST` accept no body. The Host must exactly match `127.0.0.1:8766`; any supplied Origin must exactly equal `http://127.0.0.1:5173`. CORS preflight is limited to the route's supported methods and the `Content-Type` request header—there is no wildcard origin. Requests without an Origin are accepted for local command-line use. The service only reads and writes the local SQLite database; it does not refresh monitor data or call adapters, MCP, Metro, retailers, or network services. Simulated-cart routes are local only; there are no retailer-cart, checkout, or purchase routes.

Run the UI checks with:

```sh
npm --prefix web test
npm --prefix web run build
```

The app uses Node's built-in TypeScript type stripping for its dependency-free dev server/build, so this build step does not perform a separate static TypeScript type check.

## Metro dedicated-test setup

The `metro` optional extra contains the official MCP Python SDK v2.3.0 and the upstream server pinned above, including its `login` extra (`playwright`); the base project remains installable without it. Use only a dedicated Metro test account/session and isolated test cart. `make metro-login-profile` defaults to `$HOME/.config/grocery-metro-test/cookies.json` and `$HOME/Library/Application Support/Metro Grocery Profile`; set `METRO_COOKIES_FILE` or `PROFILE_DIR` before `make` to override either path. It opens ordinary Chrome with the persistent profile; you handle login and CAPTCHA, and Chrome may autofill values saved through its Password Manager. The wrapper does not type or inspect credentials. After login, the pinned flow captures cookies into the dedicated file and runs its silent-login check. Keep the profile directory outside the repository; do not share or commit it.

To set the default cookie-file path explicitly in your shell:

```sh
export METRO_COOKIES_FILE="$HOME/.config/grocery-metro-test/cookies.json"
```

```sh
# Open Chrome for manual login; the Make target uses the safe defaults above.
make metro-login-profile

# Confirm the dedicated test session, then run one read-only cart listing.
make metro-session-check
```

`metro-session-check` prompts you to confirm the dedicated test account, computes the current cookie-file SHA-256 locally for that call, and performs one read-only cart listing; it does not print or store the fingerprint. `metro-login-profile` accepts `PROFILE_DIR` and `METRO_COOKIES_FILE` overrides; `metro-session-check` accepts `METRO_COOKIES_FILE`.

Before each direct Metro CLI call (such as pickup-store lookup or selection), confirm the cookie file belongs to the dedicated test session and refresh this guard:

```sh
export METRO_TEST_SESSION_CONFIRMED_FOR="$METRO_COOKIES_FILE"
export METRO_TEST_SESSION_CONFIRMED_SHA256="$(shasum -a 256 "$METRO_COOKIES_FILE" | awk '{print $1}')"
```

The adapter rejects missing, blank, nonexistent, or upstream-default cookie paths and validates the exact resolved path and lowercase SHA-256 before client creation. It launches the pinned module with Python isolated mode (`-I`) and does not pass the fingerprint to the child. Recompute the guard before each direct call if the upstream refreshed the cookie file. Do not retry the two direct public routes that returned HTTP 403. Stop on any CAPTCHA, MFA, or access-control denial; do not retry or tune impersonation to bypass a challenge. One live MCP page-1 query is captured in the [raw fixture](tests/fixtures/metro_mcp/search_products.cinnamon-toast-crunch.fr.json); it does not establish general or full search support. Pickup-store discovery and selection remain mock-tested. See [FEASIBILITY.md](FEASIBILITY.md) and [PROGRESS.md](PROGRESS.md) for detailed evidence and historical reports.

## Metro pickup-store selection

Find nearby pickup locations using a Canadian postal code:

```sh
.venv/bin/grocery store find metro --postal-code "J0E 2N0" --json
```

After reviewing the returned `store_id`, set the pickup store explicitly:

```sh
.venv/bin/grocery store set-pickup metro <store-id> --postal-code "J0E 2N0" --json
```

`store find` is read-only. `store set-pickup` changes the store for the whole cart, may change assortment and prices, and removes any booked timeslot; it does not book a timeslot. Both commands require the dedicated-session fingerprint guard described above; refresh it before each call, especially if the upstream refreshed the cookie file. Run `set-pickup` only after reviewing the intended store. The command fails closed unless Metro explicitly confirms the requested change; if confirmation is false or missing, inspect the dedicated cart and do not retry blindly.

## Evidence and safety

No order, payment, personal session, or personal cart action was performed. For capability statuses and supporting evidence, see [FEASIBILITY.md](FEASIBILITY.md); for validation results, milestones, and remaining proof gaps, see [PROGRESS.md](PROGRESS.md).

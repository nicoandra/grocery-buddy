# Progress — grocery integration POC

## Current outcome

The evidence report is maintained in [`FEASIBILITY.md`](FEASIBILITY.md) and [`verification/results.json`](verification/results.json). Chez Duff remains **GO WITH LIMITATIONS** for public catalog/product data and a user-mediated browser handoff. Metro remains **REQUIRES FURTHER INVESTIGATION**: the two prior ordinary no-login search routes returned HTTP 403, and the new pinned MCP full-search path is only mock-tested. These findings are limited to the tested paths; they do not establish merchant-wide impossibility.

T1, T3, and T5 are committed. T2's offline structured MCP adapter and safety follow-ups are committed as `0fdf60e`, `545283e`, and `3b85dcf`; the later pickup-store flow is local commit `b584e4b`. T6 is user-confirmed; a read-only cart listing returned three structured lines. The user reports selecting store 22 and slot 15967105, then successfully adding valid code `068100896343` through browser and MCP, with quantity 2. The user also reports an earlier CLI search returned `4022`, but the exact query/output is not preserved and browser search found no result; its earlier HTTP 409 happened before store selection, so it does not prove product invalidity. The store-flow commit's native R3-001 correction validation remains unresolved due to a stale-binding rejection. Search follow-up `f660650` was committed locally and its native review was approved and acknowledged; the review returned one non-blocking advisory (R1-001) about multiline/control characters in descriptions. No push or new live search/cart call was made. Regenerate the cookie SHA-256 before any authorized future MCP call.

## Work-unit commits

| Task | Commit | Result |
|---|---|---|
| T1 shared contract and CLI | `233a4b9` | Shared product model, CLI, and offline test foundation. |
| T2 Metro adapter | `cb2fb51` baseline; `0fdf60e` MCP client; `545283e` session binding and isolated startup; `3b85dcf` malformed-fingerprint test; `b584e4b` pickup-store flow | Existing client checks and earlier independent verification passed. New store find/set commands have 4 focused tests passing. The user reports setting store 22/slot 15967105 via website and successful browser/MCP adds of `068100896343`, quantity 2; these reports do not verify the CLI store commands. The earlier `4022` HTTP 409 preceded store selection. Rehash locally before any future authorized MCP call. |
| T3 Chez Duff adapter | `70f6933` | UCP catalog adapter and browser-only cart-add handoff. |
| T5 isolate shared CLI test | `ec43c3a` | Missing-adapter test mocks adapter resolution and cannot reach a live merchant. |
| T4 final evidence/reporting | `68a3b5d` initial report; `eed78e0` final reconciliation | Evidence reconciled; live Metro search/authenticated-cart blockers are explicitly recorded. |
| Search follow-up (feature spec T1–T3) | `f660650` | Metro pinned full search, richer search-only Metro/Duff details, and evidence reconciliation; tests pass, native review approved/acknowledged with non-blocking advisory R1-001; live Metro search remains unverified. |

## T2 offline implementation update

- Added a structured stdio client for upstream `Wingjam/metro-inc-mcp` commit `49e081dd6022dc544549af6217c9a65017fc44fc` using MCP SDK v2.3.0 as an optional `metro` extra; base installation remains independent of Metro dependencies.
- Metro search now calls structured `search_products` page 1 and returns every product in that response page instead of using the three-result `quick_search`; it preserves exact product codes and leaves unsupported details null. This full-search adapter path has offline mocks only; no live MCP search call was made.
- The adapter requires an existing explicit dedicated test cookie file, `METRO_TEST_SESSION_CONFIRMED_FOR` resolving to that path, and `METRO_TEST_SESSION_CONFIRMED_SHA256` matching its exact contents before any MCP call; missing or changed fingerprints fail before client creation. It launches the pinned module with Python isolated mode (`-I`) to prevent caller-cwd module shadowing, and does not pass the fingerprint to the child. It configures `METRO_COOKIES_FILE`, `METRO_BANNER=metro`, and `METRO_LANGUAGE=fr` for the child. The MCP SDK adds its default child-environment allowlist (`HOME`, `LOGNAME`, `PATH`, `SHELL`, `TERM`, `USER`); it does not pass the entire parent environment. The adapter resolves configured and default paths before rejecting the upstream default, including normalized aliases. All MCP tests mock the SDK client. A one-time `.venv/bin/metro-inc-mcp --help` probe failed before startup with `METRO_BANNER` unset; with `METRO_BANNER=metro`, it exited 0 with no output. The pinned entrypoint has no `--help` branch and likely started stdio; source shows the upstream server's startup does not read cookie contents or contact Metro, but the observed output cannot establish runtime duration or whether a tool ran. Offline adapter checks did not perform login or cart operations; the user later completed dedicated login and a read-only cart listing (L22). The earlier `4022` add attempt returned HTTP 409 before store selection. The user subsequently reports successful browser/MCP adds of `068100896343` after store/slot setup, with quantity 2. No live Metro search call has been made; store-flow CLI tests are mocked only.
- T6 is provisioned: the user confirmed successful dedicated login and an isolated cart. A guarded read-only cart listing succeeded (L22), and the user reports browser search found no product for `4022`. CLI `store find` and `store set-pickup` are mock-tested only; the user reports setting store 22/slot 15967105 through the website. Upstream says setting the store affects the whole cart and removes a booked timeslot. Recompute the local SHA-256 before any future authorized MCP call. Public search remains unverified after the two direct 403s. **Risk: item 1 (possible loss of booked timeslot), item 3 (shared CLI output helper), item 2 (session boundary), and item 5 (pinned MCP transport).**

## Verification

- Previous T4 full suite before the latest CLI test-isolation change: `.venv/bin/python -m pytest -q` — **27 passed, 3 subtests passed** (0.18s). T5's missing-adapter test uses the mocked adapter boundary.
- Previous full suite after the CLI test-isolation change: `.venv/bin/python -m pytest -q` — **32 passed, 5 subtests passed**. The CLI tests now patch `grocery.cli.get_adapter` locally rather than registering a fake adapter globally.
- Last full suite before adding the malformed-fingerprint-only regression: `.venv/bin/python -m pytest -q` — **34 passed, 5 subtests passed**. No full-suite rerun was made after the test-only addition.
- Last complete Metro-focused suite before that addition: `.venv/bin/python -m pytest -q tests/test_metro.py` — **14 passed, 2 subtests passed**.
- Added regression and independent recheck: `.venv/bin/python -m pytest -q tests/test_metro.py -k malformed_session_fingerprint_fails_before_cookie_read_or_client_creation` — **1 passed, 14 deselected, 4 subtests passed**.
- `.venv/bin/python -m pytest -q tests/test_duff.py` — **8 passed** (T3; L11).
- `.venv/bin/python -m pytest -q tests/test_cli.py tests/test_models.py` — **12 passed, 3 subtests passed** (T5; L12).
- `.venv/bin/grocery --help` and command-level search/product/cart/verify help — passed without merchant calls.
- `uv` was unavailable in the recorded environment; local execution used the installed `.venv` entry point.

### T2 offline validation

- **RED:** `.venv/bin/python -m pytest -q tests/test_metro.py` — 9 failed before adapter implementation; all would-be network calls were guarded by a mock, so no Metro request occurred.
- **GREEN:** `.venv/bin/python -m pytest -q tests/test_metro.py` — 10 passed after implementation; MCP subprocess/client lifecycle was mocked.
- **PRESERVE:** `.venv/bin/python -m pytest -q tests/test_metro.py -k 'product_lookup_remains_unsupported_without_starting_mcp or missing_or_unsafe_cookie_path_fails_before_client_creation'` — 2 passed, 8 deselected; the existing unsupported-detail and fail-closed session boundary remain intact. `.venv/bin/python -m pytest -q tests/test_cli.py tests/test_models.py` — 12 passed, 3 subtests passed.
- `.venv/bin/python -m json.tool verification/results.json > /dev/null` — passed.
- `git diff --check` — passed after removing one trailing space.
- At that stage, no full suite or MCP startup probe had been run, and no Metro request, login, or cart operation was performed. Later full-suite and startup-probe evidence is recorded above.

### T2 cookie-path alias correction

- **RED:** `.venv/bin/python -m pytest -q tests/test_metro.py -k cookie` — 1 failed, 1 passed, 9 deselected; the normalized `..` alias was accepted by the lexical check. The SDK client was mocked, so no process or request occurred.
- **GREEN:** `.venv/bin/python -m pytest -q tests/test_metro.py -k cookie` — 2 passed, 9 deselected after resolving both paths with `strict=False`; alias and missing/default paths fail before client parameters or lifecycle calls.
- Symlink alias coverage was not added; no temporary symlink fixture was needed for the reported `..` case.

### T2 pickup-store CLI flow

- **RED:** Four focused adapter/CLI tests failed before the new methods and command existed; no MCP process was started. The first implementation run had 2 passes and 2 failures due only to case-sensitive error wording; wording was corrected.
- **GREEN:** the four store-flow tests plus `test_set_pickup_store_rejects_changed_cookie_before_client_creation` — **5 passed**. The changed-cookie test confirms set is blocked before client creation/tool invocation.
- Full suite: `.venv/bin/python -m pytest -q` — **40 passed, 11 subtests passed** after the R3-001 fail-closed correction (false/missing `store_changed` is rejected).
- Differential check: these 13 `cli.main` argv forms matched base `HEAD` `0058238` stdout, stderr, and exit code: `search tomates --store metro --json`; `search tomates --json`; `search tomates --store metro`; `product metro p-1 --json`; `cart list metro --json`; `cart add metro p-1 --qty 2 --json`; `cart remove metro p-1 --json`; `verify --store metro --json`; `verify --json`; `search --help`; `product --help`; `cart --help`; `verify --help`. It preceded only the later test-only guard regression; production CLI code did not change after it. No live Metro tool was called.

### Metro and Chez Duff search follow-up (`f660650`; native review approved)

- Metro now requests the pinned MCP `search_products` page 1 and returns all products in that page, rather than using `quick_search`. The exact full-search schema was confirmed from the pinned package source; live search remains unverified.
- Human-readable search output now includes populated normalized fields (variant ID, description, package size, unit price, regular price, sale status, product URL, image URL) for Metro and Chez Duff. Missing fields are omitted; unknown availability remains explicitly unknown.
- Test-first evidence: Metro full-search test was RED on the old `quick_search` tool and three-result cap, then GREEN. `tests/test_metro.py`: 18 passed. CLI detail tests for Metro and Duff plus the concise product-command baseline passed; `tests/test_cli.py`: 13 passed.
- Differential comparison against a `b584e4b` archive in a temporary directory confirmed `product` and `cart list` stdout, stderr, and exit codes are unchanged with populated product detail fields. Full suite: `.venv/bin/python -m pytest -q` — **42 passed, 13 subtests passed**.
- No live Metro search, cart mutation, or other merchant call was made during this change. The work unit is committed locally as `f660650`; no push occurred.
- Native review for `f660650` was approved and acknowledged. Its sole advisory was non-blocking: “Human-readable search prints catalog descriptions verbatim. A multiline description can place subsequent lines at the same indentation as genuine product rows, making catalog text look like a separate result. The baseline did not print descriptions in human-readable search. Indent every continuation line and escape terminal control characters before rendering.” No correction was opened.

## Live merchant evidence

### Metro

- L9–L10: upstream-documented no-login `search_products` full-search GET and `quick_search` autocomplete POST each returned HTTP 403 through ordinary stdlib requests. No direct route was retried. The adapter now calls structured MCP `search_products` page 1, but this path has mock coverage only; no live MCP search call was made. The user reports an earlier CLI quick-search result included `4022`, while browser search for `4022` found no product; the original query/output is not preserved.
- No TLS/Chrome impersonation, direct denied-route retry, or live search call occurred. The user confirmed dedicated login and isolated cart; read-only cart listing succeeded (L22). The user reports store 22 and slot 15967105 were selected, then `068100896343` was added through browser and MCP; the user confirmed quantity 2. There has been no fresh full-cart read after those adds. The earlier `4022` add returned HTTP 409 before store selection, so that error does not establish product validity. CLI store discovery/selection remains mock-tested only; recompute the local SHA-256 before any future authorized MCP call. No personal session was used.
- L4 source/docs describe an MIT upstream MCP, Moi ID cookies for authenticated cart operations, one `METRO_BANNER` per instance, and possible idle session expiry. These details are not live verification.

### Marchand Chez Duff

- L5: 11 bounded live UCP catalog queries covered `tomates`, `bananes`, `pommes`, `avocats`, `fraises`, `carottes`, `lait`, `beurre`, `œufs`, `oeufs`, and `fromage`. Each returned HTTP 200 and three products; accented and unaccented egg queries had the same leading results.
- L11: live `search "tomates"` returned five variant rows across three products. The search preceded a variant-name-composition fix; that fix was fixture-tested only. Parent's live `product duff 'gid://shopify/Product/9404509520111' --json` returned product/variant IDs, product and image URLs, CAD $2.99, and `available=true`; other fields were null.
- L5 sample prices included bananas $3.59, milk 4 L $9.21, eggs 12 $5.99, and Brie $8.99/list $14.99. Package-size normalization and Waterloo-specific pricing remain unverified.
- L11: CLI `cart add` returned `requires_browser`, a variant `/cart/add` URL, and `cart_mutated:false`; it did not mutate a cart. CLI cart list/remove remain unsupported.
- L2–L3: anonymous UCP cart operations and isolated same-browser-session add/list/update/remove behavior were exercised. Same-session browser add preserved a control line and test-line removal restored it. The latest CLI handoff URL was not opened; isolated sessions do not prove normal-browser access. UCP `update_cart` replaces the full line-item list, so preserving items requires sending the complete desired cart.

## Remaining work and proof gaps

- **Metro:** dedicated test account/cart and read-only cart retrieval are verified. The user reports store 22/slot 15967105 setup and successful browser/MCP adds of valid code `068100896343`, with quantity 2; no fresh full-cart read followed. The reported `4022` search result was absent from browser search, but its original query/output is not preserved, and the earlier HTTP 409 occurred before store selection. The new full-search adapter is mock-tested only; do not claim live search accuracy. CLI store discovery/selection remains mock-tested, while the user reports setting the store via the website. No more cart mutation is authorized; do not repeat direct routes that returned 403.
- **Chez Duff:** retain public catalog/product lookup and manual handoff as the supported POC boundary. Do not claim CLI cart mutation, CLI list/remove, normal-browser session access, store-specific pricing, or normalized package units.
- **Safety:** no checkout, payment, personal session, or personal cart was used.
- **Risk:** item 1 (pickup-store state and possible timeslot loss), item 3 (shared CLI parser/dispatch), item 2 (auth/session boundary and cookie isolation), and item 5 (pinned external MCP package/transport). The `nativeRisk=medium` observations recorded in earlier task logs are distinct from this task risk.
- T4 reporting is done and T6 provisioning is complete. Metro read-only retrieval passed; the user reports a successful add for `068100896343` and quantity 2. No further cart operation is authorized. Public full-search behavior remains unverified after the two direct 403s; the new `search_products` MCP path has not been called live. The store-flow native R3-001 correction validation remains unresolved. No personal session/cart was used.

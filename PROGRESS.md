# Progress — grocery integration POC

## Current outcome

The final evidence report is reconciled in [`FEASIBILITY.md`](FEASIBILITY.md) and [`verification/results.json`](verification/results.json). Chez Duff is **GO WITH LIMITATIONS** for public catalog/product data and a user-mediated browser handoff. Metro is **REQUIRES FURTHER INVESTIGATION** after two ordinary no-login search requests returned HTTP 403. These findings are limited to the tested paths; they do not establish merchant-wide impossibility.

T1, T3, and T5 are committed. T2's offline structured MCP adapter and safety follow-ups are committed as `0fdf60e`, `545283e`, and `3b85dcf`. Independent verification and same-lineage native review approval/acknowledgement are complete. T6 is user-confirmed; a live read-only cart listing returned three structured lines. The upstream refreshed the cookie file, so regenerate its SHA-256 before another call. No cart mutation or search call was run; public search remains unverified after two 403s.

## Work-unit commits

| Task | Commit | Result |
|---|---|---|
| T1 shared contract and CLI | `233a4b9` | Shared product model, CLI, and offline test foundation. |
| T2 Metro adapter | `cb2fb51` baseline; `0fdf60e` MCP client; `545283e` session binding and isolated startup; `3b85dcf` malformed-fingerprint test | Existing client checks and earlier independent verification passed. New store find/set commands have 4 focused tests passing; no live store selection or successful cart mutation is verified. Rehash locally before each MCP call. |
| T3 Chez Duff adapter | `70f6933` | UCP catalog adapter and browser-only cart-add handoff. |
| T5 isolate shared CLI test | `ec43c3a` | Missing-adapter test mocks adapter resolution and cannot reach a live merchant. |
| T4 final evidence/reporting | `68a3b5d` initial report; `eed78e0` final reconciliation | Evidence reconciled; live Metro search/authenticated-cart blockers are explicitly recorded. |

## T2 offline implementation update

- Added a structured stdio client for upstream `Wingjam/metro-inc-mcp` commit `49e081dd6022dc544549af6217c9a65017fc44fc` using MCP SDK v2.3.0 as an optional `metro` extra; base installation remains independent of Metro dependencies.
- Maps only structured search/cart fields, caps quick-search results at three, preserves exact product codes, leaves unsupported details null, and has no product-detail-by-ID call.
- The adapter requires an existing explicit dedicated test cookie file, `METRO_TEST_SESSION_CONFIRMED_FOR` resolving to that path, and `METRO_TEST_SESSION_CONFIRMED_SHA256` matching its exact contents before any MCP call; missing or changed fingerprints fail before client creation. It launches the pinned module with Python isolated mode (`-I`) to prevent caller-cwd module shadowing, and does not pass the fingerprint to the child. It configures `METRO_COOKIES_FILE`, `METRO_BANNER=metro`, and `METRO_LANGUAGE=fr` for the child. The MCP SDK adds its default child-environment allowlist (`HOME`, `LOGNAME`, `PATH`, `SHELL`, `TERM`, `USER`); it does not pass the entire parent environment. The adapter resolves configured and default paths before rejecting the upstream default, including normalized aliases. All MCP tests mock the SDK client. A one-time `.venv/bin/metro-inc-mcp --help` probe failed before startup with `METRO_BANNER` unset; with `METRO_BANNER=metro`, it exited 0 with no output. The pinned entrypoint has no `--help` branch and likely started stdio; source shows the upstream server's startup does not read cookie contents or contact Metro, but the observed output cannot establish runtime duration or whether a tool ran. Offline adapter checks did not perform login or cart operations; the user later completed dedicated login and a read-only cart listing (L22). A subsequent add attempt returned HTTP 409 because no pickup store was selected; no successful cart mutation or public Metro search has occurred. New store-flow tests are mocked only.
- T6 is provisioned: the user confirmed successful dedicated login and an isolated cart. A guarded read-only cart listing succeeded (L22), and the user later confirmed code `4022` is absent. The CLI now exposes mock-tested `store find` and `store set-pickup`; no live store call has run. Upstream says setting the store affects the whole cart and removes a booked timeslot. Recompute the local SHA-256 before every MCP call. Public search remains unverified after the two 403s. **Risk: item 1 (possible loss of booked timeslot), item 3 (shared CLI dispatch), item 2 (session boundary), and item 5 (pinned MCP transport).**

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

## Live merchant evidence

### Metro

- L9–L10: upstream-documented no-login `search_products` full-search GET and `quick_search` autocomplete POST each returned HTTP 403 through ordinary stdlib requests. No product result was returned. T2's new structured MCP implementation is offline/mock-tested only and has not made a live `quick_search` call.
- No TLS/Chrome impersonation or denied-route retry occurred. The user confirmed dedicated login and isolated cart; read-only cart listing succeeded (L22), and code `4022` was later confirmed absent. One add attempt returned HTTP 409 because no pickup store was set; no mutation succeeded. `store find`/`store set-pickup` are implemented and mock-tested only; no live store call has run. Recompute the local SHA-256 before every MCP call. No personal session was used.
- L4 source/docs describe an MIT upstream MCP, Moi ID cookies for authenticated cart operations, one `METRO_BANNER` per instance, and possible idle session expiry. These details are not live verification.

### Marchand Chez Duff

- L5: 11 bounded live UCP catalog queries covered `tomates`, `bananes`, `pommes`, `avocats`, `fraises`, `carottes`, `lait`, `beurre`, `œufs`, `oeufs`, and `fromage`. Each returned HTTP 200 and three products; accented and unaccented egg queries had the same leading results.
- L11: live `search "tomates"` returned five variant rows across three products. The search preceded a variant-name-composition fix; that fix was fixture-tested only. Parent's live `product duff 'gid://shopify/Product/9404509520111' --json` returned product/variant IDs, product and image URLs, CAD $2.99, and `available=true`; other fields were null.
- L5 sample prices included bananas $3.59, milk 4 L $9.21, eggs 12 $5.99, and Brie $8.99/list $14.99. Package-size normalization and Waterloo-specific pricing remain unverified.
- L11: CLI `cart add` returned `requires_browser`, a variant `/cart/add` URL, and `cart_mutated:false`; it did not mutate a cart. CLI cart list/remove remain unsupported.
- L2–L3: anonymous UCP cart operations and isolated same-browser-session add/list/update/remove behavior were exercised. Same-session browser add preserved a control line and test-line removal restored it. The latest CLI handoff URL was not opened; isolated sessions do not prove normal-browser access. UCP `update_cart` replaces the full line-item list, so preserving items requires sending the complete desired cart.

## Remaining work and proof gaps

- **Metro:** dedicated test account/cart and read-only cart retrieval are verified; code `4022` is absent. The add attempt returned HTTP 409 because no pickup store is set. New CLI `store find` and `store set-pickup` commands are mock-tested, not live. Next use `store find` with the public target-store postal code `J0E 2N0` and a fresh local hash, show candidates, and wait for the user to choose one before any set; setting changes the whole cart, may change prices, and removes a booked timeslot. The official listing is `https://www.metro.ca/trouver-une-epicerie/22`. Do not bypass or repeat the two denied public search routes.
- **Chez Duff:** retain public catalog/product lookup and manual handoff as the supported POC boundary. Do not claim CLI cart mutation, CLI list/remove, normal-browser session access, store-specific pricing, or normalized package units.
- **Safety:** no checkout, payment, personal session, or personal cart was used.
- **Risk:** item 1 (pickup-store state and possible timeslot loss), item 3 (shared CLI parser/dispatch), item 2 (auth/session boundary and cookie isolation), and item 5 (pinned external MCP package/transport). The `nativeRisk=medium` observations recorded in earlier task logs are distinct from this task risk.
- T4 reporting is done and T6 provisioning is complete. T2 read-only retrieval passed; one reversible add/remove test is user-authorized but blocked pending a new product code. Public search remains unverified after two 403s. No personal session/cart was used.

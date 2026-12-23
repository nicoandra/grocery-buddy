# Progress — grocery integration POC

## Current status

### Where we are

- **Chez Duff — GO WITH LIMITATIONS.** Public catalog/product lookup and a user-mediated browser handoff are supported by the recorded evidence; CLI cart mutation, listing/removal, and normal-browser session access are not established.
- **Metro — REQUIRES FURTHER INVESTIGATION.** The two tested direct no-login HTTP search routes returned 403. Separately, one recent read-only MCP `search_products` call for `Cinnamon Toast Crunch` (`page=1`, `language=fr`) returned 13 products (`total: 13`). The response is captured as raw structured data in [the fixture](tests/fixtures/metro_mcp/search_products.cinnamon-toast-crunch.fr.json); the [manifest](tests/fixtures/metro_mcp/manifest.json) records the query and capture time (2026-12-23T00:17:54+00:00). This proves only that one query/page response, not general or full search support.

### What is verified

- The Metro capture is one live MCP page, not a suite result or a normalized CLI output. The older direct-route 403s remain path-specific evidence. A prior authenticated read-only cart listing returned three structured lines (L22); the user separately reports setting store 22/slot 15967105 via the website and adding valid code `068100896343` through browser and MCP, with quantity 2.
- Chez Duff's recorded public catalog/product evidence and browser-handoff boundary remain as summarized in [`FEASIBILITY.md`](FEASIBILITY.md).

### What remains

- The single Metro page does not establish general search accuracy, results on other pages, or live verification of the adapter's normalized output. For code `065633132115`, the raw offer fields retain a multi-buy/alternate-unit string that the working-tree adapter does not parse into normalized `unit_price`; see the detailed capture below.
- No fresh full test suite or build was run for this status update. Historical test totals below are milestones, not current verification. Metro still lacks general/full-search evidence and a fresh full-cart read after the user-reported adds; no further cart mutation is authorized.

### Working-tree boundary

The raw search fixture is untracked; its manifest and fixture README are modified, and the Metro adapter/tests also have uncommitted changes. Those worktree files are evidence for this status only and are not described as committed or delivered.

## POC work-unit commits (historical)

These implementation commits and outcomes are milestone records, not verification of the current dirty worktree and not the status of documentation-audit T3.

| Task | Commit | Result |
|---|---|---|
| T1 shared contract and CLI | `233a4b9` | Shared product model, CLI, and offline test foundation. |
| T2 Metro adapter | `cb2fb51` baseline; `0fdf60e` MCP client; `545283e` session binding and isolated startup; `3b85dcf` malformed-fingerprint test; `b584e4b` pickup-store flow | Existing client checks and earlier independent verification passed. New store find/set commands have 4 focused tests passing. The user reports setting store 22/slot 15967105 via website and successful browser/MCP adds of `068100896343`, quantity 2; these reports do not verify the CLI store commands. The earlier `4022` HTTP 409 preceded store selection. Rehash locally before any future authorized MCP call. |
| T3 Chez Duff adapter | `70f6933` | UCP catalog adapter and browser-only cart-add handoff. |
| T5 isolate shared CLI test | `ec43c3a` | Missing-adapter test mocks adapter resolution and cannot reach a live merchant. |
| T4 final evidence/reporting | `68a3b5d` initial report; `eed78e0` final reconciliation | Evidence reconciled; the then-known live Metro search/authenticated-cart blockers are explicitly recorded. |
| Search follow-up (feature spec T1–T3) | `f660650` | Metro pinned full search, richer search-only Metro/Duff details, and evidence reconciliation; tests pass, native review approved/acknowledged with non-blocking advisory R1-001. A later one-query/page MCP capture is recorded below; general/full search remains unverified. |

## Historical T2 offline implementation notes

- Added a structured stdio client for upstream `Wingjam/metro-inc-mcp` commit `49e081dd6022dc544549af6217c9a65017fc44fc` using MCP SDK v2.3.0 as an optional `metro` extra; base installation remains independent of Metro dependencies.
- Metro search now calls structured `search_products` page 1 and returns every product in that response page instead of using the three-result `quick_search`; it preserves exact product codes and leaves unsupported details null. At the time this offline implementation update was recorded, the full-search adapter path had offline mocks only and no live MCP search call had been made. A later one-query/page MCP capture is recorded below; it does not verify normalized adapter output or broader search support.
- The adapter requires an existing explicit dedicated test cookie file, `METRO_TEST_SESSION_CONFIRMED_FOR` resolving to that path, and `METRO_TEST_SESSION_CONFIRMED_SHA256` matching its exact contents before any MCP call; missing or changed fingerprints fail before client creation. It launches the pinned module with Python isolated mode (`-I`) to prevent caller-cwd module shadowing, and does not pass the fingerprint to the child. It configures `METRO_COOKIES_FILE`, `METRO_BANNER=metro`, and `METRO_LANGUAGE=fr` for the child. The MCP SDK adds its default child-environment allowlist (`HOME`, `LOGNAME`, `PATH`, `SHELL`, `TERM`, `USER`); it does not pass the entire parent environment. The adapter resolves configured and default paths before rejecting the upstream default, including normalized aliases. All MCP tests mock the SDK client. A one-time `.venv/bin/metro-inc-mcp --help` probe failed before startup with `METRO_BANNER` unset; with `METRO_BANNER=metro`, it exited 0 with no output. The pinned entrypoint has no `--help` branch and likely started stdio; source shows the upstream server's startup does not read cookie contents or contact Metro, but the observed output cannot establish runtime duration or whether a tool ran. Offline adapter checks did not perform login or cart operations; the user later completed dedicated login and a read-only cart listing (L22). The earlier `4022` add attempt returned HTTP 409 before store selection. The user subsequently reports successful browser/MCP adds of `068100896343` after store/slot setup, with quantity 2. No live MCP search call was made during the original offline implementation milestone; the later one-query/page capture is recorded below. Store-flow CLI tests are mocked only.
- T6 is provisioned: the user confirmed successful dedicated login and an isolated cart. A guarded read-only cart listing succeeded (L22), and the user reports browser search found no product for `4022`. CLI `store find` and `store set-pickup` are mock-tested only; the user reports setting store 22/slot 15967105 through the website. Upstream says setting the store affects the whole cart and removes a booked timeslot. Recompute the local SHA-256 before any future authorized MCP call. The two direct no-login routes remain blocked; one separate MCP query/page capture is recorded below. **Risk: item 1 (possible loss of booked timeslot), item 3 (shared CLI output helper), item 2 (session boundary), and item 5 (pinned MCP transport).**

## Historical verification snapshots (not current verification)

All results in this section are recorded milestone runs. No full suite or build was run for this status update, and these totals do not verify the current worktree.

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

- Metro now requests the pinned MCP `search_products` page 1 and returns all products in that page, rather than using `quick_search`. The exact full-search schema was confirmed from the pinned package source. At this milestone live search was unverified; a later one-query/page call is recorded below but does not establish general/full search.
- Human-readable search output now includes populated normalized fields (variant ID, description, package size, unit price, regular price, sale status, product URL, image URL) for Metro and Chez Duff. Missing fields are omitted; unknown availability remains explicitly unknown.
- Test-first evidence: Metro full-search test was RED on the old `quick_search` tool and three-result cap, then GREEN. `tests/test_metro.py`: 18 passed. CLI detail tests for Metro and Duff plus the concise product-command baseline passed; `tests/test_cli.py`: 13 passed.
- Differential comparison against a `b584e4b` archive in a temporary directory confirmed `product` and `cart list` stdout, stderr, and exit codes are unchanged with populated product detail fields. Full suite: `.venv/bin/python -m pytest -q` — **42 passed, 13 subtests passed**.
- No live Metro search, cart mutation, or other merchant call was made during this change. The work unit is committed locally as `f660650`; no push occurred. The later single page-1 MCP capture is separate evidence and did not exercise the mock-tested adapter mapping.
- Native review for `f660650` was approved and acknowledged. Its sole advisory was non-blocking: “Human-readable search prints catalog descriptions verbatim. A multiline description can place subsequent lines at the same indentation as genuine product rows, making catalog text look like a separate result. The baseline did not print descriptions in human-readable search. Indent every continuation line and escape terminal control characters before rendering.” No correction was opened.

## Recorded merchant evidence and provenance

### Metro

- L9–L10: upstream-documented no-login `search_products` full-search GET and `quick_search` autocomplete POST each returned HTTP 403 through ordinary stdlib requests. No direct route was retried; these denials remain specific to those routes.
- A later live, read-only MCP call used `search_products(query="Cinnamon Toast Crunch", page=1, language="fr")`. The raw structured response records `total: 13` and 13 products on that page, in [the fixture](tests/fixtures/metro_mcp/search_products.cinnamon-toast-crunch.fr.json); [the manifest](tests/fixtures/metro_mcp/manifest.json) identifies the pinned package and capture timestamp. This is one query/page only, not evidence of general or full search, and it is not normalized CLI output. The page includes cinnamon-related and unrelated products rather than exact-brand matches only.
- Normalization gap in that raw response: code `065633132115` has `price: "9.00"`, `price_text: "2 / 9,00 $"`, `on_sale: true`, `regular_price: null`, and `unit_price: "ou 6,99 $ ch. 1,27 $ /100 g"`. The current working-tree adapter maps `price` to `9.0` and `on_sale` to `true`, but leaves `regular_price` and parsed `unit_price` null; it does not interpret the combined offer string. Keep the raw offer distinct from the normalized fields.
- The user reports an earlier CLI quick-search result included `4022`, while browser search for `4022` found no product; the original query/output is not preserved. The earlier `4022` add returned HTTP 409 before store selection, so that error does not establish product validity.
- No TLS/Chrome impersonation or direct denied-route retry occurred. The user confirmed dedicated login and an isolated cart; a read-only cart listing succeeded (L22). The user reports selecting store 22 and slot 15967105 through the website, then adding valid code `068100896343` through browser and MCP; the user confirmed quantity 2. There has been no fresh full-cart read after those adds. CLI store discovery/selection remains mock-tested only; recompute the local SHA-256 before any future authorized MCP call. No personal session was used.
- L4 source/docs describe an MIT upstream MCP, Moi ID cookies for authenticated cart operations, one `METRO_BANNER` per instance, and possible idle session expiry. These details are not live verification.

### Marchand Chez Duff

- L5: 11 bounded live UCP catalog queries covered `tomates`, `bananes`, `pommes`, `avocats`, `fraises`, `carottes`, `lait`, `beurre`, `œufs`, `oeufs`, and `fromage`. Each returned HTTP 200 and three products; accented and unaccented egg queries had the same leading results.
- L11: live `search "tomates"` returned five variant rows across three products. The search preceded a variant-name-composition fix; that fix was fixture-tested only. Parent's live `product duff 'gid://shopify/Product/9404509520111' --json` returned product/variant IDs, product and image URLs, CAD $2.99, and `available=true`; other fields were null.
- L5 sample prices included bananas $3.59, milk 4 L $9.21, eggs 12 $5.99, and Brie $8.99/list $14.99. Package-size normalization and Waterloo-specific pricing remain unverified.
- L11: CLI `cart add` returned `requires_browser`, a variant `/cart/add` URL, and `cart_mutated:false`; it did not mutate a cart. CLI cart list/remove remain unsupported.
- L2–L3: anonymous UCP cart operations and isolated same-browser-session add/list/update/remove behavior were exercised. Same-session browser add preserved a control line and test-line removal restored it. The latest CLI handoff URL was not opened; isolated sessions do not prove normal-browser access. UCP `update_cart` replaces the full line-item list, so preserving items requires sending the complete desired cart.

## Remaining work and proof gaps

- **Metro:** dedicated test account/cart and read-only cart retrieval are verified. The single live MCP sample is limited to `Cinnamon Toast Crunch`, page 1, with 13 products; it does not establish general/full search or page-2 behavior. Adapter mapping remains mock-tested; the fixture is raw MCP data, and the `065633132115` multi-buy/alternate-unit offer is not fully normalized. The user reports store 22/slot 15967105 setup and successful browser/MCP adds of valid code `068100896343`, with quantity 2; no fresh full-cart read followed. The reported `4022` search result was absent from browser search, but its original query/output is not preserved, and the earlier HTTP 409 occurred before store selection. CLI store discovery/selection remains mock-tested, while the user reports setting the store via the website. No more cart mutation is authorized; do not repeat direct routes that returned 403.
- **Chez Duff:** retain public catalog/product lookup and manual handoff as the supported POC boundary. Do not claim CLI cart mutation, CLI list/remove, normal-browser session access, store-specific pricing, or normalized package units.
- **Safety:** no checkout, payment, personal session, or personal cart was used.
- **Risk:** item 1 (pickup-store state and possible timeslot loss), item 3 (shared CLI parser/dispatch), item 2 (auth/session boundary and cookie isolation), and item 5 (pinned external MCP package/transport). The `nativeRisk=medium` observations recorded in earlier task logs are distinct from this task risk.
- T4 reporting is done and T6 provisioning is complete. Metro read-only retrieval passed; the user reports a successful add for `068100896343` and quantity 2. No further cart operation is authorized. The direct no-login routes remain blocked by their observed 403 responses; one separate MCP query/page is captured above, but it does not verify general/full search or normalized CLI output. The store-flow native R3-001 correction validation remains unresolved due to a stale-binding rejection. No personal session/cart was used.

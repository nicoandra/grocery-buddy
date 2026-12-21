# Progress — grocery integration POC

## Current outcome

The final evidence report is reconciled in [`FEASIBILITY.md`](FEASIBILITY.md) and [`verification/results.json`](verification/results.json). Chez Duff is **GO WITH LIMITATIONS** for public catalog/product data and a user-mediated browser handoff. Metro is **REQUIRES FURTHER INVESTIGATION** after two ordinary no-login search requests returned HTTP 403. These findings are limited to the tested paths; they do not establish merchant-wide impossibility.

T1, T3, and T5 are committed. T2's offline structured MCP adapter and safety follow-ups are committed as `0fdf60e`, `545283e`, and `3b85dcf`. Independent verification and same-lineage native review approval/acknowledgement are complete; public search remains unverified after two 403s, and authenticated cart validation is blocked on T6. Native acknowledgement closes review authority only and does not authorize delivery.

## Work-unit commits

| Task | Commit | Result |
|---|---|---|
| T1 shared contract and CLI | `233a4b9` | Shared product model, CLI, and offline test foundation. |
| T2 Metro adapter | `cb2fb51` baseline; `0fdf60e` MCP client; `545283e` session binding and isolated startup; `3b85dcf` malformed-fingerprint test | Offline checks and targeted independent verification passed; native review approved/acknowledged; public search remains unverified after 403s, and auth/cart testing is blocked on T6. |
| T3 Chez Duff adapter | `70f6933` | UCP catalog adapter and browser-only cart-add handoff. |
| T5 isolate shared CLI test | `ec43c3a` | Missing-adapter test mocks adapter resolution and cannot reach a live merchant. |
| T4 final evidence/reporting | `68a3b5d` initial report; `eed78e0` final reconciliation | Evidence reconciled; live Metro search/authenticated-cart blockers are explicitly recorded. |

## T2 offline implementation update

- Added a structured stdio client for upstream `Wingjam/metro-inc-mcp` commit `49e081dd6022dc544549af6217c9a65017fc44fc` using MCP SDK v2.3.0 as an optional `metro` extra; base installation remains independent of Metro dependencies.
- Maps only structured search/cart fields, caps quick-search results at three, preserves exact product codes, leaves unsupported details null, and has no product-detail-by-ID call.
- The adapter requires an existing explicit dedicated test cookie file, `METRO_TEST_SESSION_CONFIRMED_FOR` resolving to that path, and `METRO_TEST_SESSION_CONFIRMED_SHA256` matching its exact contents before any MCP call; missing or changed fingerprints fail before client creation. It launches the pinned module with Python isolated mode (`-I`) to prevent caller-cwd module shadowing, and does not pass the fingerprint to the child. It configures `METRO_COOKIES_FILE`, `METRO_BANNER=metro`, and `METRO_LANGUAGE=fr` for the child. The MCP SDK adds its default child-environment allowlist (`HOME`, `LOGNAME`, `PATH`, `SHELL`, `TERM`, `USER`); it does not pass the entire parent environment. The adapter resolves configured and default paths before rejecting the upstream default, including normalized aliases. All MCP tests mock the SDK client. A one-time `.venv/bin/metro-inc-mcp --help` probe failed before startup with `METRO_BANNER` unset; with `METRO_BANNER=metro`, it exited 0 with no output. The pinned entrypoint has no `--help` branch and likely started stdio; source shows the upstream server's startup does not read cookie contents or contact Metro, but the observed output cannot establish runtime duration or whether a tool ran. No login or cart operation was performed.
- T6 has not provisioned the session. Authenticated cart validation and overall T2 completion remain blocked; public search remains unverified after the two 403s. **Risk: item 2 (auth/session boundary and cookie isolation) and item 5 (pinned external MCP package/transport).**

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

## Live merchant evidence

### Metro

- L9–L10: upstream-documented no-login `search_products` full-search GET and `quick_search` autocomplete POST each returned HTTP 403 through ordinary stdlib requests. No product result was returned. T2's new structured MCP implementation is offline/mock-tested only and has not made a live `quick_search` call.
- No TLS/Chrome impersonation, alternate route attempt, login, browser profile, or cart write occurred; cart methods remain blocked for live validation without a dedicated test session. The one-time `--help` probe is described above. Pinned source shows upstream server startup does not read cookie contents or contact Metro; no tool invocation or live request is evidenced. No personal session was used.
- L4 source/docs describe an MIT upstream MCP, Moi ID cookies for authenticated cart operations, one `METRO_BANNER` per instance, and possible idle session expiry. These details are not live verification.

### Marchand Chez Duff

- L5: 11 bounded live UCP catalog queries covered `tomates`, `bananes`, `pommes`, `avocats`, `fraises`, `carottes`, `lait`, `beurre`, `œufs`, `oeufs`, and `fromage`. Each returned HTTP 200 and three products; accented and unaccented egg queries had the same leading results.
- L11: live `search "tomates"` returned five variant rows across three products. The search preceded a variant-name-composition fix; that fix was fixture-tested only. Parent's live `product duff 'gid://shopify/Product/9404509520111' --json` returned product/variant IDs, product and image URLs, CAD $2.99, and `available=true`; other fields were null.
- L5 sample prices included bananas $3.59, milk 4 L $9.21, eggs 12 $5.99, and Brie $8.99/list $14.99. Package-size normalization and Waterloo-specific pricing remain unverified.
- L11: CLI `cart add` returned `requires_browser`, a variant `/cart/add` URL, and `cart_mutated:false`; it did not mutate a cart. CLI cart list/remove remain unsupported.
- L2–L3: anonymous UCP cart operations and isolated same-browser-session add/list/update/remove behavior were exercised. Same-session browser add preserved a control line and test-line removal restored it. The latest CLI handoff URL was not opened; isolated sessions do not prove normal-browser access. UCP `update_cart` replaces the full line-item list, so preserving items requires sending the complete desired cart.

## Remaining work and proof gaps

- **Metro:** further investigation needs a merchant-supported public route or an explicitly authorized dedicated test session. The two denied routes must not be bypassed or repeated without new evidence.
- **Chez Duff:** retain public catalog/product lookup and manual handoff as the supported POC boundary. Do not claim CLI cart mutation, CLI list/remove, normal-browser session access, store-specific pricing, or normalized package units.
- **Safety:** no checkout, payment, personal session, or personal cart was used.
- **Risk:** item 2 (auth/session boundary and cookie isolation) and item 5 (pinned external MCP package/transport). The `nativeRisk=medium` observations recorded in earlier task logs are distinct from this task risk.
- T4 final evidence/task-status reconciliation is in progress. Public Metro search remains unverified after two 403s; authenticated cart validation is blocked on T6. No personal session or cart was used.

# Progress — grocery integration POC

## Current outcome

The final evidence report is reconciled in [`FEASIBILITY.md`](FEASIBILITY.md) and [`verification/results.json`](verification/results.json). Chez Duff is **GO WITH LIMITATIONS** for public catalog/product data and a user-mediated browser handoff. Metro is **REQUIRES FURTHER INVESTIGATION** after two ordinary no-login search requests returned HTTP 403. These findings are limited to the tested paths; they do not establish merchant-wide impossibility.

T1, T3, and T5 are committed. T2 remains blocked. This T4 reporting unit does not change the task-document status, adapter source, or commit history; the parent owns task closure and all commits.

## Work-unit commits

| Task | Commit | Result |
|---|---|---|
| T1 shared contract and CLI | `233a4b9` | Shared product model, CLI, and offline test foundation. |
| T2 Metro adapter | `cb2fb51` | Fail-closed adapter; remains blocked because two documented public search routes returned HTTP 403. |
| T3 Chez Duff adapter | `70f6933` | UCP catalog adapter and browser-only cart-add handoff. |
| T5 isolate shared CLI test | `ec43c3a` | Missing-adapter test mocks adapter resolution and cannot reach a live merchant. |
| T4 final evidence/reporting | no commit | This reporting unit is prepared; task status and commit remain parent-owned. |

## Verification

- `.venv/bin/python -m pytest -q` — **27 passed, 3 subtests passed** (final full offline suite; 0.18s). T5's missing-adapter test uses the mocked adapter boundary.
- `.venv/bin/python -m pytest -q tests/test_metro.py` — **7 passed** (T2; L9–L10).
- `.venv/bin/python -m pytest -q tests/test_duff.py` — **8 passed** (T3; L11).
- `.venv/bin/python -m pytest -q tests/test_cli.py tests/test_models.py` — **12 passed, 3 subtests passed** (T5; L12).
- `.venv/bin/grocery --help` and command-level search/product/cart/verify help — passed without merchant calls.
- `uv` was unavailable in the recorded environment; local execution used the installed `.venv` entry point.

## Live merchant evidence

### Metro

- L9–L10: upstream-documented no-login `search_products` full-search GET and `quick_search` autocomplete POST each returned HTTP 403 through ordinary stdlib requests. No product result was returned.
- No TLS/Chrome impersonation, alternate route attempt, login, browser profile, cookie, cart write, or personal session was used. Cart methods remain unsupported for this POC without a dedicated test session.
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
- **Risk:** none for Task Size. The `nativeRisk=medium` observations recorded in earlier task logs are distinct from Task Size risk.
- Parent review, T4/task-document closure, and commits remain outside this unit.

# Progress — grocery integration POC

## Current scope and status

- T1 remains in progress. Its shared unit includes the S2 `Product`, quantity-bearing `CartLine`, adapter protocol/registry, CLI commands, and tests. Parent-observed setup/smoke results are recorded below; no task-document status was changed.
- T2 Metro and T3 Chez Duff are not complete. L5 gives bounded live Chez Duff catalog-search evidence, but no merchant-specific adapter was added here. T1 made no merchant requests.
- `verification/results.json` intentionally keeps all 18 capabilities for both merchants `UNKNOWN` with null evidence. It is a baseline only, not a reconciled status report; later tasks must populate it without treating fixture tests as merchant evidence.
- The CLI does not implement checkout, load credentials, or control a browser session. Combined search/verify preserve available-store output and report per-store errors with a nonzero exit when any store fails. Cart-add handoff mappings are passed through; `None` means the adapter completed the mutation.

## Parent-provided merchant evidence — conservative handoff, not T1 verification

### Chez Duff

- L2: public Shopify product JSON returned HTTP 200 with product/variant IDs, prices, availability, images, and grams fields. The collection endpoint `/collections/all/products.json?limit=5` returned HTTP 429 once and was not retried. Public suggest search returned tomato results; `/api/mcp` returned 404. These observations are endpoint-specific and do not establish a shared CLI adapter.
- L2: live UCP catalog calls returned real IDs, URLs, images, CAD prices, and availability. Samples included `Tomate rouge LOCALE` (product `9404509520111`, variant `49614929101039`, CAD $2.99, available) and `Tomate rouge - Petite` (variant `51565388529903`, CAD $1.19). Package-size semantics remain uncertain; no units should be inferred.
- L2: anonymous UCP cart add/list/update/remove and quantity-change/restore operations were verified. `update_cart` replaces the full line-item list; preserving items requires sending the full desired cart. One initial create attempt raised `KeyError: 'cart'` because the parser assumed `structuredContent.cart`; that attempt's outcome is uncertain. `continue_url` testing only confirmed a redirect to checkout; it is not evidence for the manual-cart flow.
- L2: an isolated browser showed Shopify cart permalinks can open products, but a test-only permalink replaced the existing control line; a control-only permalink restored it. Do not describe permalinks as merging an existing cart. Waterloo-specific pricing remains unverified; no pickup location was selected.
- L3: in an isolated Playwright context, `/cart.js` showed a control item. Same-session `/cart/add.js` added a test variant while preserving the control; `/cart/update.js` changed then removed the test line, leaving the control. Direct `/cart/add` navigation also merged the test item in that isolated session. This does not establish access to the user's normal browser session. No personal profile was touched.
- L5: parent ran 11 bounded UCP `search_catalog` queries (`tomates`, `bananes`, `pommes`, `avocats`, `fraises`, `carottes`, `lait`, `beurre`, `œufs`, `oeufs`, `fromage`) using `CA`, `QC`, `fr-CA`, `CAD`; all returned HTTP 200 with three products at limit 3. Accented and unaccented egg queries had the same leading products. Samples: `Tomate rouge - Petite` $1.19 (variant `51565388529903`), `Tomate rouge LOCALE` $2.99 (variant `49614929101039`), `Bananes - Main de 6` $3.59, `Fraises de serre LOCALE - 340g` variants $6.99–$13.00, `Lait 3,25% - 4L` $9.21, `Oeufs larges - 12` $5.99, `Fromage en grains 1Kg` $19.99, and `Brie Brise du matin – 300 g` $8.99 with list price $14.99. Sampled variants reported available. Strawberry prices span variants; do not assign prices to package sizes without variant-level size evidence. Names state the sizes shown above, but broader package/unit normalization is not established.

### Metro

- L4 source/repository facts only: `Wingjam/metro-inc-mcp` was public and non-archived; GitHub reported a 2026-12-05 push and latest commit `49e081d`. It is MIT-licensed, requires Python >=3.11, and lists `mcp[cli]>=2`, `curl_cffi>=0.17`, and `selectolax>=1`; Playwright is optional for login. Source/README describe no-login `quick_search`/`search_products`, one `METRO_BANNER` per instance, and authenticated cart tools using Moi ID cookies. The documented login flow is interactive and sessions may expire after roughly 30–45 minutes idle. These are source/docs observations only.
- L4 live evidence: Metro's public homepage was retrievable; `/recherche?filter=tomates` returned HTTP 404, which does not establish search failure. No live product result or product fields have been confirmed. No dedicated test session was provided, so no Metro login/cart test was authorized; no credentials, login, or cart actions were used. Product search/IDs/images/CAD price/package/availability remain UNKNOWN; add/remove are BLOCKED for this work without a dedicated test login; cart preservation/browser access remain UNKNOWN. Authentication, store pricing, session behavior, and MCP usefulness are PARTIAL based only on source/docs.

## T1 validation and preservation

- Original T1 test-first baseline: the stdlib suite first failed 5 tests because the package/CLI did not exist; after implementation it passed 7 tests. Two intermediate runs each had one cart-add wording assertion failure before the expectation was corrected.
- Parent-contract RED: `.venv/bin/python -m pytest -q` before the follow-up implementation — 6 failed, 6 passed, 3 subtests passed. Failures exposed missing `CartLine`, loss of successful combined output, and discarded cart-add handoffs.
- Parent-contract GREEN: `.venv/bin/python -m pytest -q` after implementation — 12 passed, 3 subtests passed. Parent installed pytest 9.2.0 in ignored project-local `.venv`; the earlier pytest-unavailable note is superseded (the previous baseline had 7 tests and 3 subtests).
- Parent-observed local setup: `.venv/bin/python -m pip install -e .` — passed; `.venv/bin/grocery --help` — passed; `.venv/bin/python -m pytest -q` — 12 passed, 3 subtests passed. The tracking document is a separate local commit (`462398c`); task-unit commit IDs are recorded in the task document as each task closes.
- Help: `PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python3 -m grocery.cli --help` — passed.
- Combined fake-only smoke: registered a local Metro fake, left Duff unavailable, and ran `search tomates --json` — output preserved Metro's product plus Duff's per-store error and exited 2. No merchant/cart API was called.
- Earlier fake-only single-store JSON smoke also passed and retained normalized null fields.
- Follow-up PRESERVE check: initial and final `git status --short --untracked-files=all` sets match; the pre-existing `odd/tasks/grocery-integration-poc.md` remains unchanged and no out-of-scope files were added. `git diff --check` emitted no whitespace errors (new files are untracked, so status comparison is the scope check).
- T1 remains in progress; task-document status was not changed.

## Next actions

- T2/T3 should add independent merchant adapter modules implementing the shared protocol and record their own real-merchant evidence in `verification/results.json`.
- Keep product/package fields null unless directly observed. Do not use cart permalinks as a preservation strategy or treat same-session isolated-browser behavior as access to the user's normal browser.
- T3 remains incomplete despite L5's successful bounded catalog searches; verify the adapter separately and preserve the stated cart/session limitations.

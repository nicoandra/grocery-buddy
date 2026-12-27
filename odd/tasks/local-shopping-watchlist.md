# Local Shopping Watchlist
**Objective:** Local tracking counterpart for the shopping watchlist feature.
**Full spec:** [`todo/local-shopping-watchlist.md`](../../todo/local-shopping-watchlist.md)

## Specs

### S1 — Original request
```text
works good so far.

what would be a good next step in this project? i think it can be me to add products i want to buy, so the system warns me when i should go get them.

then, when the script runs, we'll look at what i bought, and we'll remove the items from the cart; so remaining items stay there for the next iteration until i remove them.
```

### S2 — Clarification
```text
I want to use all those method in paralel. So once one rule matches, boom. So I'd like to do "add now", "add when convenient"; and when convenient will ask me which rule to pick; showing by default the latest rule use for that product
```

### S3 — Selected decisions (original; later corrections preserved in S4–S7)
- `Local desired-items list`
- `Review exact matches first` — historical purchase-snapshot completion path; superseded by L5–L7 and the later local simulated-cart correction in S6.
- `Multiple rules per item`
- `Ready immediately`

### S4 — Historical favorite/wishlist and cart request (L5; superseded)
- L5 originally requested one-way favorite-to-wishlist integration and an explicit real-Metro cart action. The favorite integration is superseded by S7 (L10–L11), and the real-Metro destination is superseded by S6 (L8–L9).
- Retained as historical decision context only; it is not an active behavior requirement.

### S5 — Ready-item eligibility and quantity choice (L6–L7)
- “Add now” items and “Add when convenient” items with a currently matching rule are eligible for the explicit local simulated-cart action. Waiting items remain on the wishlist.
- Preserve exact store/product-code identity. For a ready offer with an explicit minimum quantity, use the offer-derived `intended_quantity` that covers the saved desired quantity; otherwise use the saved desired quantity. Keep the saved wishlist quantity unchanged.
- Show matching offer quantities. If matching offers imply different effective quantities, require the user to choose and confirm a quantity before local persistence for that item; do not mutate the cart for it before confirmation. If all matching offers imply the same effective quantity, no quantity ambiguity or extra choice remains.

### S6 — Local simulated-cart correction (L8–L9)
- The request is recorded verbatim at L8; the selected answer at L9 is `Move to a local mock cart — Remove it from the wishlist and show it in a clearly labeled simulated cart; never imply it reached Metro.`
- This supersedes the real-Metro destination and remote cart-confirmation contract in S4–S5. Preserve the prior rule decisions, ready-only eligibility, effective-quantity behavior, and user choice when matching offers imply different quantities.
- The explicit action writes to a persistent local simulated cart only, moves an item out of the active wishlist only after successful local persistence, and retains it on failed or uncertain writes. Make no network, MCP, Metro, or other retailer calls; never imply a real cart action or include checkout/purchase behavior.
- Favorite/source membership is separate from the local simulated cart. S7 records the later explicit decision that favorites and wishlist membership are also independent.

### S7 — Independent favorites and wishlist (L10–L11)
- Selected decision: `Keep the lists independent` — favorites control crawling/indexing only. Favorite/unfavorite actions change only favorite/source membership and never add, update, or remove wishlist items.
- Create or update wishlist items only through an explicit wishlist action in the product UI. Wishlist edits and removal do not change favorite/source membership.
- The local simulated cart remains separate from monitor source membership and is changed only through its explicit local action under S6.

### S8 — Local offer entry (L12)
- Selected decision: `Add local offer entry — Let me enter offer minimum quantity, offer total, and single-unit baseline locally; then all three rule methods can work without retailer calls.`
- Enter offer details locally in the Product Explorer wishlist UI for an existing monitor product-fetch observation. Store the details in a separate local offer store, apart from monitor source membership and append-only monitor price observations. Make no network, MCP, Metro, or other retailer calls.
- Attach each entry to the exact `(store, product_code)` identity and the exact monitor observation it describes. Capture a positive integer offer minimum quantity, an explicitly supplied offer total for the item's derived intended quantity, a single-unit baseline price, and currency.
- Use the existing S5 formula to derive `intended_quantity` and multiply the baseline by that same quantity. Show the derived intended quantity before saving so the user knows what the entered offer total covers.
- Store all offer details entered for one monitor observation together in one timestamped batch linked to that observation. Target-total and savings use only the batch linked to the newest monitor fetch/observation for the exact identity; history-drop uses eligible recorded monitor observations under S5, which are the sole history for that rule.
- Missing, invalid, or currency-incomparable inputs do not match. Preserve S5 restrictions: do not parse price text, infer totals, or mutate monitor data. This is a bounded local-only input path, not a source/API contract or a real cart action.

### S9 — Current-fetch offers and retained batch history (L13, clarified by L14)
- The newest stored monitor fetch/observation for an exact `(store, product_code)` is the current fetch. Only the offer batch linked to that fetch, containing all offer details entered for it, is current and eligible for target-total/savings readiness.
- Offer batches linked to older fetches remain stored as historical values and are not current or eligible as target-total/savings evidence. If the newest fetch has no linked offer batch, target-total/savings have no current offer evidence and cannot match. New monitor fetches do not automatically call or mutate the local offer store.
- A batch identifier plus offer identity can support alert deduplication. Keep S5 quantity/currency restrictions; retain older batches without overwriting or deleting them or adding automatic expiry. Existing monitor observations remain the sole history for the 90-day price-drop rule.
- Local offer details are attached to the monitor observation they describe and do not mutate monitor data; there is no separate manual-price history. This path makes no retailer, network, MCP, or Metro calls and adds no user-facing input fields.

### S10 — Existing wishlist add and order semantics (L22)
- Add products to the existing local wishlist through both CLI and UI.
- `min-qty to buy` means minimum desired units saved as the wishlist quantity.
- `Next order` means ready immediately but still requires the existing explicit manual simulated-cart action; do not move automatically.
- `When in a deal` means wait until any current matching rule, including a qualifying price-drop rule.
- Keep the wishlist and simulated cart distinct. Make no retailer, network, or MCP calls.

### S11 — Product Explorer search, scrolling, and explicit price context (L25–L27, L29–L30)
- Restore an in-place client-side search/filter over already-loaded products and an independently scrollable product list, so list scrolling does not scroll the whole page.
- Preserve explicit monitor price-option context. Plot every historical listing price and every explicit `price_options` value at its observation time. Keep options and their explicit quantities distinguishable; do not suppress the chart because a multi-unit option exists.
- Restore a visible current offer summary that lists explicit minimum quantities and totals. Derive per-unit price only as explicit offer total divided by explicit minimum quantity, and label it calculated. Derive savings against the same observation's explicit one-unit option total multiplied by the offer minimum quantity, and label it calculated; show no derived percentage if that baseline is missing. Do not carry the quoted `8%` forward as a calculated result.
- Do not infer any other price or quantity beyond explicit metadata and these accepted formulas. Keep monitor price options separate from current/historical local wishlist offer batches; show local saved batches only when they exist.
- Make no external calls and do not write or mutate monitor data.
- User report (verbatim):
```text
we actually had "in place search" with the text-area that would do client-side filtering ; and that doesn't seem to be there. the product list was also scrollable on its own, now it scrolls the whole page. so i think we got a big UI regression
```

## Tasks

- T1 [COMPLETED; S1, S3, S7] — Local wishlist persistence + explicit CRUD only. Support exact `(store, product_code)` identities, preserve product-code strings and saved quantities, and provide local operations for explicit wishlist create/update/edit/removal. No monitor refresh, automatic favorite sync, or writes through the read-only monitor API. Blocks T2, T3, and T6. Final commit: `381581c`. Commits `de41ca2` and `495a7e1` contained the now-superseded automatic favorite sync and are not final behavior. Risk: none — favorite sync was removed in `381581c`, and monitor refresh behavior is unchanged.
- T2 [COMPLETED; S2, S3, S5, S6, S8, S9] — Persist locally entered offer-detail batches linked to the exact monitor product-fetch observations they describe, and evaluate all three rule methods plus ready alerts. Support “add now” and “add when convenient,” parallel rules with OR semantics, and the latest rule set as an editable default for the exact product. Target-total and savings evaluate only the batch linked to the newest stored monitor fetch/observation for the exact identity; older linked batches remain historical, and a newest fetch without a linked batch has no current offer evidence. History-drop uses existing monitor price observations as its sole 90-day history under S5. A batch identifier plus offer identity can support alert deduplication. Route: stored wishlist item + local offer batches linked to monitor observations + monitor price observations → readiness/alert result. New fetches do not automatically call or mutate the local offer store. No retailer calls or monitor-data mutations. Depends on T1; blocks T3 and T6. Commits: `a1ab92a` (T2a persistence/schema; native review closed/approved), `11332ea` (T2b rule evaluation/readiness; native assessment medium, review not due). Verification: `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:tests python3 -m unittest test_wishlist test_wishlist_persistence test_wishlist_rules test_storage test_monitor_api` passed (33 tests). Risk: item 1 (additive SQLite schema plus durable local offer batches and ready-alert records)
  - T2a [COMPLETED] — Persistence/schema slice: `src/grocery/models.py`, `src/grocery/wishlist.py`, and `tests/test_wishlist_persistence.py`; cover rule settings/defaults, additive migration, offer-batch persistence/validation/history, and public alert persistence/deduplication. Commit: `a1ab92a`. Native review: closed/approved. Risk: item 1 (additive schema and durable offer/alert state).
  - T2b [COMPLETED] — Rule evaluation/readiness slice: `src/grocery/wishlist_rules.py` and `tests/test_wishlist_rules.py`; cover the three rules, current-fetch eligibility, history comparison, readiness, and alert emission/deduplication. Commit: `11332ea`. Native assessment: medium; review not due. Risk: none.
- T3 [BLOCKED; S5, S6, S7, S8, S9, S10] — Integrate wishlist data and ready-versus-waiting states in the Product Explorer/local user flow: exact identity, explicit wishlist create/update/edit/removal, saved quantity/mode/rules, and clear readiness. For S10, the UI uses the clarified labels (`Minimum quantity to buy`, `Next order`, `When in a deal`) and semantics when adding to the existing local wishlist: save minimum desired units as wishlist quantity; `Next order` is ready immediately but still requires the existing explicit manual simulated-cart action; `When in a deal` waits for any current matching rule. Collect and display local offer minimum quantity, offer total for the derived intended quantity, single-unit baseline, and currency for the exact monitor product-fetch observation the details describe. Show the derived intended quantity before saving; display current offers only from the batch linked to the newest fetch and distinguish batches linked to older fetches as historical, non-current evidence. When the latest fetch has no linked offer batch, show that target-total/savings have no current offer evidence. Show effective simulated-cart quantities (offer-derived when an explicit matching offer minimum exists; otherwise saved quantity). Do not implement a retailer-cart action or call retailer services; new fetches do not automatically call or mutate the local offer store. Implementation is split into T3a (local Python HTTP boundary), T3c (narrow CSP allowance for that boundary), and T3b (Product Explorer UI integration). Prerequisites T1 and T2 are complete; blocks T7. Commits-to-date: T3a `5413630`; T3b initial `040b671` and S10 follow-up `e897b37`; T3c `f802a10` (verification/review pending).
  - T3a [COMPLETED] — Implement a separate local Python wishlist/offer HTTP boundary at `127.0.0.1:8766`, loopback-only, with exact Host/Origin checks for the Product Explorer origin. Use the existing wishlist/store/rule APIs while leaving `src/grocery/monitor_api.py` GET/HEAD-only. Do not include simulated-cart routes in T3a. Make no external retailer, network, MCP, or Metro cart calls. Risk: item 2, item 5 (local write API boundary plus managed local-service startup). Commit: `5413630`. Native review: closed/approved. Independent public-contract verification: complete. Post-commit verification: `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:tests python3 -m unittest test_wishlist_api test_wishlist_persistence test_wishlist_rules test_monitor_api` passed (34 tests).
  - T3c [COMPLETED; RISK ITEM 2] — Added a standalone high-risk security guard for the Product Explorer's local wishlist API: allow only `http://127.0.0.1:8766` in `connect-src`, retaining `'self'` and `http://127.0.0.1:8765`. The public server test asserts the exact `connect-src` source list with no wildcard or broad scheme; other security headers and routes remain unchanged. Independent Risk-item-2 verification met. Exact scope: candidate `f802a105d03b8c97b7af3a0a3d5655602b551538` against baseline `ee42ebba97d4b59c4b7228847ffe7c6f0770dcf0` (three changed paths in the linked worktree). Candidate and baseline: `node --test web/test/server.test.mjs` passed (2/2); `npm --prefix web test` passed (7/7). Parent spot check passed (2/2). Independent runtime comparison covered 16 loopback response cases; statuses, bodies, routes, other security headers, and non-`connect-src` CSP remained unchanged. No external or retailer calls. S5–S10 were not mapped to this security-only verification; the S6/S10 no-retailer boundary remained intact. Native review: the first broad preflight stopped with `lens_context_budget_exceeded` before authority creation; scope was then reduced in a linked worktree to this exact T3c commit (three changed paths). Native review closed/approved/acknowledged under lineage `review-ca8596965b734add`. Commit: `f802a10`.
  - T3b [BLOCKED; S10] — Implemented the Product Explorer UI integration using the T3a boundary, with exact `(store, product_code)` identity, explicit wishlist actions, local offer entry, current-versus-historical evidence, and ready/waiting display. For S10, use the displayed labels (`Minimum quantity to buy`, `Next order`, `When in a deal`) and semantics for adding to the existing local wishlist: save minimum desired units as wishlist quantity; `Next order` is ready immediately but still requires the existing explicit manual simulated-cart action; `When in a deal` waits for any current matching rule. T3a is complete; remains blocked on T3c verification/review. Risk: none unless a named item actually applies. Initial commit: `040b671`; S10 follow-up commit: `e897b37` (13 web tests passed; native assessment medium, review not due).
- T4 [S4] — **SUPERSEDED / OBSOLETE by S6 (L8–L9).** Historical task to explore and validate the Metro cart confirmation contract. Do not perform this exploration or use a Metro adapter/read-back; local persistence confirmation replaces the remote contract. Retained only to preserve task history.
- T5 [S4, S5] — **SUPERSEDED / OBSOLETE by S6 (L8–L9).** Historical task to send ready items to the real Metro cart. Do not implement it; the active local simulated-cart work is T6–T7.
- T6 [NATIVE REVIEW UNRESOLVED; S6, S7] — Implemented persistent local simulated-cart storage, `GET /api/simulated-cart`, and the explicit ready-only `POST /api/wishlist/{store}/{product_code}/simulated-cart` action. The API re-evaluates local readiness, preserves exact identity and saved desired quantity, derives effective quantities from current matching offers, requires a valid choice for differing quantities, and atomically persists the cart item with removal of the active wishlist item. Failed writes and rejected input leave wishlist/cart state unchanged. Readiness is snapshot-checked in the write transaction; stale observations/batches conflict, and differing existing cart rows are not overwritten. No network, MCP, Metro, or other retailer calls; no checkout/purchase behavior. Risk: item 1 (explicit persisted wishlist/cart state change) and item 4 (concurrent state changes). Commit: `bfa053d`. Verification: complete relevant Python suite passed (57 tests, with non-failing SQLite `ResourceWarning`s); independent loopback verification passed (31 tests). The API implementation remains in place, but the native review is unresolved: authority remains `correction_required` for R1-001/R1-002, and neither finding is resolved. The missing piece is a usable native recovery/review path: recovery repeatedly fails because installed Pi 1.12.0 embeds reviewer digest `7295593c...` while the recorded assets digest is `c757216e...`; `gentle-ai sync` was a no-op. The authorized correction was rejected on a stale/mismatched binding before provider mutation; an abandon call with only the lineage ID was rejected for missing input. No native mutation succeeded, and no source edits were made. Per the user's request in L31, stop the unavailable native review and continue with the remaining work. No review closure or approval is claimed. Depends on completed T1, T2, and T3a; T7 UI implementation is authorized to proceed while this review remains unresolved.
- T7 [IMPLEMENTED; S6, S7] — Integrated the simulated-cart workflow in the Product Explorer through the existing local wishlist/simulated-cart API only. The UI labels the destination as a local simulation and explicitly says Metro's cart is unchanged; only ready wishlist items expose the move action; stored cart rows show desired and effective quantities; differing eligible quantities require an explicit selection before the API can persist; waiting items and monitor favorite/source membership remain unchanged. TDD: RED observed for missing `#simulated-cart-panel`, then missing `#simulated-cart-quantity-choice`; GREEN: `node --test web/test/product-flow.test.mjs` passed (15 tests). Parent verification: `npm --prefix web test` passed (26/26); `node --test web/test/product-flow.test.mjs` passed (15/15). Independent verification: S5–S7 met. An independent scratch probe had one fixture-log assertion failure (`[null, {}]` vs `[{}]`); this was not an app defect, and later assertions in that probe were not reached. Risk: item 1 (persistent local cart move) is provided by the existing T6 API and the T7 UI flow is verified against its public contract; item 4 (stale/concurrent state) is delegated to that API boundary and no new UI concurrency test was added. Native T7 review is closed/approved and acknowledged under lineage `review-40e35702ba90a4e5`. T6 native review remains unresolved (`correction_required`; R1-001/R1-002 unresolved); no approval is claimed. Commit: `64d2529`.
- T8 [COMPLETED; S10] — Add a separate CLI operation to add a product to the existing local wishlist with the same minimum desired quantity and order semantics as S10, using existing local storage and preserving exact `(store, product_code)` string identity. Keep this distinct from the merchant `cart add` command; do not call the simulated-cart move endpoint. T8 only is complete; the overall feature remains in progress. Commit: `87cb24b7eb8c56cfca39e95d7314cc3854527fde`.
- T9 [COMPLETED; S11] — Restore the Product Explorer's in-place client-side product filtering and independently scrollable product list, and preserve explicit monitor price-option context. Plot every historical listing price and every explicit `price_options` value at its observation time; keep options and their explicit quantities distinguishable, and do not suppress the chart because a multi-unit option exists. Restore a visible current option summary with explicit minimum quantities and totals; derive and label calculated per-unit prices as explicit total divided by minimum quantity, and calculate/label savings against the same observation's explicit one-unit total multiplied by minimum quantity, with no derived percentage if that baseline is missing. Keep local wishlist offer batches separate and show them only when present. Route: Explorer UI/filter/list/chart/summary CSS + read-only monitor price-option projection as needed + public UI/API tests. No external calls or monitor writes. Commit: `a4a3811` (prior slice); completed source commit: `f6aa972`. Verification: focused chart RED (explicit totals matching listings were omitted) then GREEN; `npm --prefix web test` passed (22 tests); `node --test web/test/product-flow.test.mjs` passed (11 tests); `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:tests python3 -m unittest test_monitor_api test_monitor_refresh` passed (20 tests); `git diff --check` passed. Search remains client-side without extra API requests; list-scroll CSS is unchanged and previously browser-verified at L27. No local wishlist offer batches were synthesized. Risk: live page screenshot could not be rechecked because `127.0.0.1:5173` refused connection; behavior and read-only data boundaries are covered by tests. Native assessment: medium, review not due.

## Log

L1:
```text
works good so far.

what would be a good next step in this project? i think it can be me to add products i want to buy, so the system warns me when i should go get them.

then, when the script runs, we'll look at what i bought, and we'll remove the items from the cart; so remaining items stay there for the next iteration until i remove them.
```

L2:
```text
I want to use all those method in paralel. So once one rule matches, boom. So I'd like to do "add now", "add when convenient"; and when convenient will ask me which rule to pick; showing by default the latest rule use for that product
```

L3: Selected decisions: `Local desired-items list`; `Review exact matches first`; `Multiple rules per item`; `Ready immediately`.

L4: The current purchased-product snapshot is not transaction proof; candidates require user confirmation. This purchase-snapshot completion path is superseded by L5–L6.

L5:
```text
Your conclusion is wrong. "Favorites" are items we should add in our DB for "crawling and indexing". This keeps prices available in our DB. "Wishlist" are items I want to buy either "now" or "when they drop". We'll remove items from the "wishlist" when we say "send to cart", which will open the real metro cart and add the items of the wishlist. When the items are added to the REAL cart, they disappear from my wishlist. Then I take care of buying them.
```

L6:
```text
Ready items only — Only Add now items and items with a currently matching rule can be sent; waiting items remain on the wishlist.
```

L7:
```text
Choose before sending — “Show the matching offer quantities and let me choose; don't add that item until I confirm a quantity.”
```

L8:
```text
lets make a "mocked" add to cart for now, so we can rely on local without accessing external resources
```

L9: Selected decision: `Move to a local mock cart — Remove it from the wishlist and show it in a clearly labeled simulated cart; never imply it reached Metro.`

L10:
```text
Need to know what is that T1 thing you came up with. We might just ignore it if it doesn't make sense to me
```

L11: Selected decision: `Keep the lists independent` — `Favorites only control crawling/indexing. Add wishlist items explicitly from the product UI; no automatic favorite-to-wishlist sync.`

L12: Selected decision: `Add local offer entry — Let me enter offer minimum quantity, offer total, and single-unit baseline locally; then all three rule methods can work without retailer calls.`

L13:
```text
The offers are stored historically. Each time we save a product price for that day we store all offers. Valid offers are those in the MOST RECENT PRODUCT FETCH, and we keep history for all of them. Latest entry is the current entry, older entries are historical values and not necessarily up to date.
```

L14: We don't store "manual prices". That concept does not exist.

L15: Confirmed the T3 implementation split: T3a is a separate loopback-only Python wishlist/offer HTTP boundary at `127.0.0.1:8766`, with exact Host/Origin checks for the Product Explorer origin, and T3b is the Product Explorer UI integration through that boundary. T3a leaves `src/grocery/monitor_api.py` GET/HEAD-only and does not add simulated-cart routes. Reason: the existing Node server is static-only with no Python persistence bridge; a separate loopback Python service avoids changing the read-only monitor API and avoids a brittle subprocess/duplicated storage path. Explicitly retain no external retailer, network, MCP, or Metro cart calls.

L16: T3a’s native review approved the candidate with three non-blocking advisory findings: `R1-001`, `R2-001`, and `R3-001`.

L17: `design/metro-watchlist-dashboard/` is linked to the tracked feature `odd/tasks/local-shopping-watchlist.md`. Chosen artboard: `02-product-explorer.html`. Alternatives: `01-chart-first.html` and `03-calm-overview.html`.

L18: Updated the 02 Product Explorer artboard for the T3b local wishlist/readiness flow. 01 and 03 remain alternatives.

L19: Browser smoke reached the Product Explorer at `http://127.0.0.1:5173`, but the wishlist API fetch to `http://127.0.0.1:8766` was blocked by the exact policy `connect-src 'self' http://127.0.0.1:8765`. The UI already targets only the exact loopback API origin, and browser/API tests otherwise pass. Decision: add T3c as a standalone high-risk security guard to allow only `http://127.0.0.1:8766` in `connect-src`, retaining `'self'` and `http://127.0.0.1:8765`, and make T3b depend on T3c so the CSP change can receive separate native review. No other security headers or routes change.

L20: Implemented T6 as a separate local simulated-cart storage/API slice with ready-only moves, authoritative readiness re-evaluation, exact product identity, desired/effective quantity persistence, choice-required handling, atomic wishlist removal, and failure retention. Added `GET /api/simulated-cart` and `POST /api/wishlist/{store}/{product_code}/simulated-cart`; no frontend, CSP, retailer, network, or checkout code was changed. Focused validation passed (31 tests); the complete relevant Python command passed (57 tests, with non-failing SQLite `ResourceWarning`s from existing tests); `git diff --check` passed. No commit was made. Risk item 1 remains pending its standalone work-unit commit, later native review, and one independent verifier.

L21: Parent-confirmed T6 hardening policy: pass the evaluated current-observation/current-offer-batch identity internally and validate it under `BEGIN IMMEDIATE`; a stale snapshot returns HTTP 409 without changing the cart or active wishlist. Never overwrite a differing existing cart row when the identity has been re-added; return a conflict and retain the active item. A completed repeated move with no active wishlist item remains idempotent. Risk item 4 (concurrent state changes) is tracked with item 1; no commit has been made.

L22: User wording (verbatim):
```text
the feature i need is "add product to the wishlist, with min-qty to buy, and with an order like `next order` or `when in a deal`. that's what i need. both CLI and UI.
```
Selected clarifications: `Minimum units I want`; `Ready now; manual add`; `Any current matching rule`. Earlier selection: `CLI command for the existing wishlist`.

L23: S10 follow-up evidence — T3b UI follow-up commit `e897b370e626eb0535d7602313f8275fe9a98a3d`: 13 web tests passed; native assessment medium, review not due. T3b remains in progress because T3c native verification/review is unresolved. T8 CLI commit `87cb24b7eb8c56cfca39e95d7314cc3854527fde`: `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:tests python3 -m unittest test_cli test_wishlist test_wishlist_persistence test_wishlist_rules test_wishlist_api test_storage` passed (60 tests); native assessment medium, review not due. Four non-failing SQLite ResourceWarnings were traced to pre-existing test fixtures.

L24: Reconciliation — T3 remains blocked pending T3c verification/review: T3a `5413630`, T3b initial `040b671` plus S10 follow-up `e897b37` (medium assessment, review not due), and T3c `f802a10`; T3b remains blocked on T3c, whose verifier stopped before probes (0 tests), requires explicit authorization after setup repair, and still awaits native review. T6 commit `bfa053d` has the 57-test suite and 31-test independent loopback verification evidence, but remains blocked/incomplete: native correction required for R1-001/R1-002; one bounded correction was authorized, capture rejected stale/mismatched binding before provider mutation, no source edits occurred, and the exact provider-issued binding is awaited.

L25: User-reported UI and price regressions (verbatim):
```text
need you to restart the UI because i don't see changes. I remember seeing at some point the "offer", but now it shows only one price (and is wrong)
```
```text
Appears as increased from CAD $6.29 to CAD $10.58 , but in reality CAD $10.58 is the price for 2. Also the products at left can't be scrolled on its own, when i scroll it scrolls the whole page rather than just the producs
```

L26: Read-only findings — the previous `feat/metro-watchlist-store-links` worktree contains client-side in-place product filtering, independent product-list scrolling, and monitor price-option details; the current branch omitted those surfaces. The current wishlist API is connected, but it has no current or historical local offer batch for this product. The exact monitor metadata for the reported `$10.58 for 2` observation has not been verified. Do not merge unrelated branch commits.

L27: Parent-observed T9 evidence — the current stored observation for `metro/029145081064` has `price=10.58`, `price_text="2 / 10,58 $"`, `unit_price="ou 6,29 $ ch. 1,06 $ /100 g"`, and `size="500 g"`. After the read-only legacy-payload fallback, the monitor API returns explicit 1-unit CAD $6.29 and 2-unit CAD $10.58 total price options, with an explicit CAD $1.06/100g basis and no computed per-item price. The browser shows “Offer total for minimum purchase 2 units” and the option details. Search filters 24→1 with no additional monitor API requests. The product list measures 370px client height / 1980px scroll height with `overflow-y: auto`; setting list `scrollTop` to 500 kept page scroll at 0. Browser console errors: 0. Parent-reported validation: `npm --prefix web test` (18 passed); `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:tests python3 -m unittest test_monitor_api test_monitor_refresh` (20 passed); `git diff --check` passed. T9 is still IN PROGRESS, uncommitted, pending commit/assessment. The active DB has no local wishlist offer batches for this identity.

L28: T9 completion — Commit `a4a3811` on `feat/grocery-store-integration-poc`. Parent validation: `npm --prefix web test` passed (18 tests); `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:tests python3 -m unittest test_monitor_api test_monitor_refresh` passed (20 tests); `git diff --check` passed. Browser verified search filtering 24→1 with no additional monitor API requests; list `scrollTop` moved to 500 while page scroll stayed at 0; the selected product showed min buy 1 unit CAD $6.29 and min buy 2 units CAD $10.58 total with CAD $1.06/100g basis. Browser console errors: 0. The local wishlist API remains separate and no local offer batch was synthesized. Native assessment: medium, review not due. Risk: none — additive read-only option metadata; consumer tests cover behavior and no write behavior changed.

L29: User request (verbatim):
```text
next thing: when many prices exist, we need to plot them all. if possibly plot them normalized "per unit"

  In a previous version we also had the prices listed above, ie "1 unit 5.99, min 2 units 10.58, savings 8%" ; that was incredibly useful. we want to restore it.
```

L30: Selected decision: `Calculate and label both`.

L31: User request (verbatim):
```text
well if you can't keep moving forward then stop the "test" that you can't actually run and continue with the rest of the work. don't be cryptic on "t6" and similar codes. BE CLEAR and concise on what is missing and i'll try to help
```

Per this request, stop the unavailable native review and continue with the remaining work. T6 remains `correction_required` for R1-001/R1-002; the native review is not closed or approved, and no native mutation succeeded. T7 UI implementation is authorized to proceed while T6 remains unresolved.

L32: Parent report (verbatim): `Error: unsupported agent "p" (valid: antigravity, claude-code, codex, conductor, cursor, gemini-cli, github-copilot-cli, hermes, kilocode, kimi, kiro-ide, openclaw, opencode, pi, qwen-code, trae-ide, vscode-copilot, windsurf)`. Parent-observed package evidence: provider continuation command `.../.gentle-ai/v5.4.0/gentle-ai sync --agent pi`; local binary 5.4.0/package manifest 5.6.0; docs show `gentle-ai sync` without an agent. No alternate syntax was verified and no sync was rerun.

L33: User-run provider command `/Users/nico/.pi/agent/npm/node_modules/gentle-pi/.gentle-ai/v5.4.0/gentle-ai sync --agent pi` succeeded: `Agents synced: pi`; `Managed components synced: skills`; three files changed under `/Users/nico/.agents/skills/_shared/`. The review was acknowledged and authority burned; delivery remains ordinary repository policy. The one returned model-run forecast: tool `gentle_review_capture_group`; status `blocked`; outcome `reviewer-model-run-forecast`; cost_forecast transport `pi_host_relay`; model_runs `4`; lenses `[review-risk, review-resilience, review-readability, review-reliability]`; blocker category `consent`; scope `review-step`; actor `user`; next_step `Resolve the returned consent or model-run confirmation through the host using its current binding. This diagnostic grants no consent.`

Non-blocking findings and claims (unchanged):
- R1-001, lens risk, location `web/src/main.ts:944-946`, severity WARNING, disposition informational: `If the user switches from product A to product B and starts editing B while A’s cart move is pending, A’s successful response clears the active wishlist item and exits edit mode without checking which product is selected. This can interrupt B’s unsaved edit and make its saved wishlist entry appear absent. The code does not delete B from storage.`
- R3-001, lens reliability, location `web/src/main.ts:939-942`, severity WARNING, disposition informational: `After a move request returns an error or an unconfirmed response, the UI retains the wishlist item but does not reload either list. The message tells the user to refresh both lists, yet no refresh action is provided; a user can be left with stale cart contents after an uncertain write.`
- R4-001, lens resilience, location `web/src/main.ts:925-930`, severity WARNING, disposition informational: `If the move POST succeeds but its response is lost or invalid, the UI reports the move as unconfirmed and retains the wishlist item in its local state. The server may already have atomically moved it, so retrying can encounter a missing wishlist item; the UI does not refresh either list on this failure path despite instructing the user to do so.`

L34: User-provided T3c verification results: candidate and baseline each passed `node --test web/test/server.test.mjs` (2/2) and `npm --prefix web test` (7/7); parent spot check passed (2/2); independent runtime comparison covered 16 loopback response cases with statuses, bodies, routes, other security headers, and non-`connect-src` CSP unchanged. Independent Risk-item-2 verification met; no external/retailer calls. The first broad native review preflight stopped with `lens_context_budget_exceeded` before authority creation; scope was reduced in a linked worktree to exact T3c commit `f802a105d03b8c97b7af3a0a3d5655602b551538` (three changed paths) against `ee42ebba97d4b59c4b7228847ffe7c6f0770dcf0`; native review closed/approved/acknowledged under lineage `review-ca8596965b734add`. S5–S10 were not mapped to this security-only verification; S6/S10 no-retailer boundary remained intact.

The one returned model-run forecast fields: tool `gentle_review_capture_group`, status `blocked`, outcome `reviewer-model-run-forecast`, cost_forecast transport `pi_host_relay`, model_runs `2`, lenses `[review-risk, review-reliability]`, mutation_performed `false`, mutation_outcome `none`, blocker category `consent`, scope `review-step`, actor `user`, next_step `Resolve the returned consent or model-run confirmation through the host using its current binding. This diagnostic grants no consent.`, automatic_retry `false`. No reviewer findings were returned.

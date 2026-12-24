# Metro Watchlist UI — Product explorer
Feature size: M (one screen plus a local read-only query contract)
Target route: `/product-explorer` (map to the existing router during implementation); stack: local TypeScript browser UI with a local read-only SQLite backend where needed

## Specs

S1: “Implement the design artboard design/metro-watchlist-dashboard/02-product-explorer.html

Artboard: design/metro-watchlist-dashboard/02-product-explorer.html
Title: Product explorer
Tradeoff: Fast discovery and selection; less room for at-a-glance portfolio trends

Implement it in the project's real stack. Use the artboard as the visual spec: map its parts to the project's existing components and styles, and do not copy the artboard HTML verbatim.

Report progress with the gentle_design tool: action "handoff", target "metro-watchlist-dashboard/02-product-explorer.html", status "in_progress" when you start; status "implemented" when it is done, with previewUrl set to the running app's loopback URL (localhost, 127.0.0.1 or [::1]) when one is running, so the canvas can compare it with the artboard.
This design is not linked to an ODD feature document: size it under the project's ODD rules as usual.
This handoff itself commits nothing.”

S2:
- “I want to have a graph plotting the product prices in time.”
- “the layout should be ready for the different options we'll add to the UI (which will be product search, add product to cart, see my cart).”
- “mostly with white background, and light blue and greenish colors.”

S3: “Scope this work to a local TypeScript browser UI reading SQLite through a local, read-only backend where needed; keep Metro refresh user-invoked and separate; do not implement cart mutations in this feature; treat cart/search as future-facing UI unless backed by explicit later approval.”

S4: “Add to your TODO list:

* note the LEFT side ie the "Products
19 products in snapshot" section, should scroll on it's own. I shouldn't need to scroll down to find a product and then back up to see the actual graph.
*"LISTING OBSERVATION Not a price paid" should not be shown, we don't need that.
* Remove "Amounts shown in CAD; missing prices are not estimated or connected."
* Remove "Each point is a captured storefront listing for the selected product, not a purchase or checkout record. No unit-price comparisons are made."
* Remove "Captured listing amounts over time · no unit-price normalization"
* Remove "Listing observations, not checkout totals"
* Remove "Selected product · latest observation"
* Remove "Most recent observed listing"
* Include a link to see the product in the store page.
* Include the store name, now we have Metro but we might have other stores (specially IGA)
* Remove "Products in the local snapshot"”

S5: Selected option: “Extend storage, refresh, API, and UI”. Effect: “Persist authoritative store/product URL data, expose it through the API, and render store names and links. This expands the task across multiple layers.”

S6: “Tried to start the API, but port is used. Do we have any way to kill running instances? We should have one in the makefile”

## Tasks

- T1 [S1, S3] — Provide a local query-only API for product discovery and product price-history data backed by SQLite; enforce read-only database access and no write endpoints; keep Metro refresh user-invoked and separate. Route: `/product-explorer` data queries. Commit: `b8c5647` (`feat(api): add read-only monitor query API`).
- T2 [S1, S2, S3] — Wire the product explorer to the read-only query API and show product prices over time; use existing project components/styles and preserve clear space for future product search, add-to-cart, and cart UI without implementing search behavior or cart mutations absent later approval. Route: `/product-explorer`. Status: done. Commit: `e15b95d`.
- T3 [S1, S2] — Match the artboard's visual hierarchy and white/light-blue/greenish palette; make the screen responsive and accessible, including keyboard operation and an accessible summary/label for the price graph. Route: `/product-explorer`. Status: done. Commit: `e15b95d`.
- T4 [S1, S3] — Verify read-only API/SQLite behavior, UI wiring, responsive layouts, accessibility, and visual fidelity against the artboard; verify the explorer does not trigger Metro refresh or mutate cart state. Route: `/product-explorer`. Status: done. Commit: `e15b95d`.
- T5 [S5] — Persist explicit store identity and optional authoritative product URL through monitor storage, refresh, and API; add an additive nullable URL migration only if needed; never guess or construct product URLs. Route: `/product-explorer` data path. Status: in_progress. Commit: pending.
- T6 [S4-S5] — Make the product list independently scrollable; remove all copy specified in S4; display the explicit store name and a product-page link using authoritative URL data. Route: `/product-explorer`. Status: pending until T5 is complete. Commit: pending.
- T7 [T1, S3, S6] — Start the API from the foreground `make monitor-api` target with a project-local owner-only (0600) Unix-domain control socket; implement `make monitor-api-stop` as an exact shutdown request/ack over that socket, never by PID, signal, or TCP-port identification. Reject malformed/unexpected messages and fail safely for absent, stale, or occupied socket paths without unlinking arbitrary files. Preserve the read-only HTTP behavior and document that stop applies only to instances started with the managed Make target. Route: local monitor API process lifecycle. Status: blocked (native review cannot proceed because the user-authorized capture limit is exhausted). Commit: pending.

Risk (high): A localhost DB/API can still be reached by local processes or potentially induced requests from hostile web pages; restrict the service to loopback, constrain allowed origins/hosts, and expose only the required read-only query surface.

## Log

L1: “Implement the design artboard design/metro-watchlist-dashboard/02-product-explorer.html

Artboard: design/metro-watchlist-dashboard/02-product-explorer.html
Title: Product explorer
Tradeoff: Fast discovery and selection; less room for at-a-glance portfolio trends

Implement it in the project's real stack. Use the artboard as the visual spec: map its parts to the project's existing components and styles, and do not copy the artboard HTML verbatim.

Report progress with the gentle_design tool: action "handoff", target "metro-watchlist-dashboard/02-product-explorer.html", status "in_progress" when you start; status "implemented" when it is done, with previewUrl set to the running app's loopback URL (localhost, 127.0.0.1 or [::1]) when one is running, so the canvas can compare it with the artboard.
This design is not linked to an ODD feature document: size it under the project's ODD rules as usual.
This handoff itself commits nothing.”

L2: T1's API and public-interface tests were independently verified, and `make test` passed with 76 tests and 26 subtests; no Metro calls were made.

L3: Coverage: S1–S3 (T2–T4). Web tests passed 7/7, web build passed, `make test` passed (76 tests, 26 subtests), and `git diff --check` passed. Browser loaded a 19-product snapshot through the read-only API at 1440×900 and 390×844 with no horizontal overflow; desktop showed one chart marker and a 745×218 chart, with visible nav toggle and collapse/expand state. Fresh isolated browser console had 0 errors. Independent API/UI probe passed Host/Origin rejection, unchanged read-only bytes, GET-only credentials-omitted UI, and no Metro/cart/refresh. Native assessment could not assess the aggregate dirty workspace because other tracked changes are unrelated; no lifecycle was started. Parent will record the UI work-unit commit hash after committing.

L4: Add to your TODO list:

* note the LEFT side ie the "Products
19 products in snapshot" section, should scroll on it's own. I shouldn't need to scroll down to find a product and then back up to see the actual graph.
*"LISTING OBSERVATION Not a price paid" should not be shown, we don't need that.
* Remove "Amounts shown in CAD; missing prices are not estimated or connected."
* Remove "Each point is a captured storefront listing for the selected product, not a purchase or checkout record. No unit-price comparisons are made."
* Remove "Captured listing amounts over time · no unit-price normalization"
* Remove "Listing observations, not checkout totals"
* Remove "Selected product · latest observation"
* Remove "Most recent observed listing"
* Include a link to see the product in the store page.
* Include the store name, now we have Metro but we might have other stores (specially IGA)
* Remove "Products in the local snapshot"

L5: “commit what we have. then implement the changes of your todo list”

L6: User-selected option: “Extend storage, refresh, API, and UI”. Offered effect: “Persist authoritative store/product URL data, expose it through the API, and render store names and links. This expands the task across multiple layers.”

L7: User reported an occupied API port and chose to leave the currently running instance untouched. Added a PID-verified `monitor-api-stop` requirement and scoped tests; test coverage uses a fake `ps` and a dry run for the SIGTERM branch. No process signals, database operations, or network calls were performed. Independent verification remains pending for this high-risk process-stop behavior.

L8: User-selected option: “Leave it running; add the target”. The existing API instance was left untouched while stop control was changed to an owner-only Unix-domain request/ack channel; no process was signaled.

L9: “Tried to start the API, but port is used. Do we have any way to kill running instances? We should have one in the makefile”

L10: Parent test results: `.venv/bin/python -m pytest tests/test_monitor_api_stop.py -q` — 7 passed; `.venv/bin/python -m pytest tests/test_monitor_api.py -q` — 9 passed, 9 subtests; `git diff --check` — passed. The independent verifier’s verdict was T7 met. Caveat: a same-user process can replace the socket path between `lstat` and `unlink`. Native assess failed because of an untracked-file declaration; the subsequent inspect offered a fresh start. No START or capture occurred because the user-authorized capture limit is exhausted.

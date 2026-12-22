# Metro Price Indexer
Objective: capture Metro MCP read responses for monitor inputs, then store the monitored products and daily price observations locally.
Branch: `feat/grocery-store-integration-poc` | Delivery: `ask-on-risk` | Test runner: `pytest`

## Specs

### S1 — Seed the monitor from Metro MCP product lists
The user specified:

> we want to store the products we see in these methods from the MCP library:
>
> ```
> view_favorites    the account's saved favorites ("Mes favoris"), with prices and saved quantities    yes
> add_to_favorites    save one or more products to the favorites    yes
> remove_from_favorites    remove a product from the favorites    yes
> view_purchased_products    products bought in past online orders ("Mes achats précédents"), with today's prices    yes
> ```
>
> we'll add those products to our "monitor"

Acceptance: preserve stable product identity and the returned product fields; retain favorite saved quantity and source membership when available. Check against captured structured MCP fixtures. The monitor is local state; price-history records are separate from source membership.

### S2 — Record daily prices
The user specified:

> and every day we'll check them and store the prices of the day.
>
> whis will be our 1st part

Acceptance: store timestamped price observations from the available read views, without treating current prices on the purchased-products list as historical order prices. Use SQLite tables for stable monitor identity (`store` + text product code), source membership and saved favorite quantity, and append-only price observations. Store CAD amounts as integer cents, observation time in UTC, and each source product payload as JSON with SQLite JSON validity/query support. Expose storage operations to ingest structured MCP responses and retrieve monitored products and ordered price history. Check with deterministic SQLite tests.

### S3 — Defer multi-offer logic
The user specified:

> for now we ignore the "multi offer". If I see one I'll bring that concern back. we want to focus on what we know, not on unkowns.

Acceptance: do not add multi-buy or bundle-price schema or behavior in this phase; preserve only known returned price/package fields and leave missing data unknown.

### S4 — Fixture-first implementation order
The user specified:

> good. so for now let's do ths; create a folder where we store the responses from Metro (or MCP) for all the endpoints we'll need for the indexer.
>
> then, once we have the fixtures, you can create the SQLITE DB, the tables, and the "storage" mechanism.

Acceptance: capture read-only view responses as structured fixtures before implementing the SQLite schema/storage. Validate the fixture JSON and document tool arguments/provenance. Do not call the favorites mutation tools for fixture capture.

### S5 — Keep a persistent Chrome profile for manual Metro login
The user specified:

> We need a mix of both. A Chrome with Profile. I handle login and captcha, but with pre-filled values from the profile. Once I login, you take the Cookies as it happens now. So it's a mix of both; basically the same thing we have now, BUT WITH THE ADDITION OF PERSISTED PROFILE

Acceptance: let the user select a persistent Chrome profile; the user handles login and CAPTCHA with profile-prefilled values; preserve the existing cookie capture and validation flow.

## Tasks

- T1 | S1, S4 | inline; capture and validate read-only fixtures under `tests/fixtures/metro_mcp/` | done; fixture JSON and manifest verified; commit: `1e8b2ce`
- T2 | S1-S4 | inline after T1; add SQLite tables/storage and deterministic tests | done; focused and full suites passed; native assessment not due; commit: `b2898cc`
- T3 | S1-S2 | inline; add a user-run live refresh command that appends complete read-only Metro observations to SQLite | done; focused/full checks passed; native assessment medium/not due; commit: `9213300`
- T4 | S5 | inline; add an explicitly selected persistent Chrome-profile login wrapper while preserving manual authentication and cookie capture | done; focused/full checks and independent verification passed; native review approved and acknowledged; Risk: item 2 (authentication/profile credential flow); commits: `7aaa503`, `40342bc`

## Log

- L1 — User request verbatim:
  > good. so for now let's do ths; create a folder where we store the responses from Metro (or MCP) for all the endpoints we'll need for the indexer.
  >
  > then, once we have the fixtures, you can create the SQLITE DB, the tables, and the "storage" mechanism.
  >
  > does this sound good?
- L2 — Inspected the pinned `metro-inc-mcp` package. `view_favorites` returns `FavoriteList` (including products, saved quantities, and a freshness note); `view_purchased_products` is paginated and returns current prices for online-purchased products. Favorites can be stale across site copies. `add_to_favorites` and `remove_from_favorites` mutate Metro state and are not needed by the read-only indexer.
- L3 — Created the fixture directory. The first authorized read-only `view_favorites` call failed because the dedicated Metro session had expired after silent login failed. No response fixture was written, `view_purchased_products` was not called, and no retry was made. Waiting for the user to renew the dedicated session locally; do not share cookies or credentials.
- L4 — Initial forecast at tracking: roughly 120–180 authored changed lines across fixtures, SQLite storage, tests, and docs; one inline work unit per task. No source code has been written.
- L5 — Added `tests/fixtures/metro_mcp/README.md` with the read-only fixture scope, pagination/freshness caveats, and capture status. No tests apply to this documentation-only change; no MCP response fixture exists yet.
- L6 — User reports: “refreshed”. The dedicated test session was reported ready; resume only the authorized read-only fixture calls, with no keepalive job.
- L7 — Captured `view_favorites` (19 favorites) and `view_purchased_products` page 1 (0 products, total 0); no further purchased-product pages were needed. JSON validity, required fields, counts, and manifest consistency passed a bounded Python validation. No source code changed.
- L8 — Both read-only MCP calls logged in successfully and refreshed the configured cookie file. No periodic keepalive is needed; reauthenticate locally if a later call reports expiry.
- L9 — Fixture inspection confirmed 19 unique favorite product codes; structured product fields include price/regular price, size, unit price, weighting, saved quantity, and other catalog metadata. All present price amounts use at most two fractional digits. The installed SQLite 3.54.1 runtime successfully supports `json_valid` and `json_extract`.
- L10 — Added `tests/test_storage.py`; RED was observed (`ModuleNotFoundError: grocery.storage`). Added the initial `src/grocery/storage.py` implementation. Focused GREEN and broader checks were pending at that point.
- L11 — Focused GREEN passed: `./.venv/bin/python -m pytest tests/test_storage.py -q` reported 4 passed, including reopening the file-backed database. Full suite and final diff checks remain pending.
- L12 — Added strict boolean-type assertions for extracted `on_sale` and `is_weighted`. A focused run failed because SQLite returned integer 0/1; storage now converts those extracted values back to Python booleans. Focused rerun and suite were pending at that point.
- L13 — Focused GREEN after the boolean fix passed: 4 tests in 0.07s. Full suite and final whitespace checks were pending at that point.
- L14 — Full suite passed: 46 tests and 13 subtests in 0.35s. `git diff --check` and explicit trailing-whitespace checks across all seven authored files passed. Forecast was 120–180 lines; current authored files total 435 lines excluding generated JSON. Slice boundary: T1 fixture/docs commit separate from T2 storage/tests commit; no publishing authorized.
- L15 — T1 commit `1e8b2ce` was assessed at native risk medium because `tests/fixtures/metro_mcp/manifest.json` is a configuration change. Native `reviewDue` was false (`under_budget`), so no review was started. T2 adds a new module rather than modifying existing shared behavior.
- L16 — T2 commit `b2898cc` passed focused and full tests; the native assessment of the committed range from `68a2abad12360e0076fba6a42a980400e90c8b31` returned medium (`executable_change` at `src/grocery/storage.py`) with `reviewDue: false` (`under_budget`). No native review was started.
- L17 — User request verbatim: “but then i'll need to manually login every single day... if we allow the chrome profile to be selected we could make you click the dropdowns and fill in the values”
- L18 — User decision verbatim: “We need a mix of both. A Chrome with Profile. I handle login and captcha, but with pre-filled values from the profile. Once I login, you take the Cookies as it happens now. So it's a mix of both; basically the same thing we have now, BUT WITH THE ADDITION OF PERSISTED PROFILE”
- L19 — T3 implementation evidence: `make monitor-refresh` fetches read-only favorites and all purchased-product pages before recording one UTC snapshot; focused and full tests passed. No live call was made. Commit: `9213300`; native assessment medium, review not due.
- L20 — T4 implementation evidence: selected profile is passed to ordinary Chrome, login/CAPTCHA remain manual, and the pinned upstream flow writes/checks the same dedicated cookies. Focused tests (3), full suite (57 + 13 subtests), and a dummy Make argv probe with literal `$` path components passed. No live Chrome or Metro call was made. Independent item-2 verification found no blockers. Native R1-001 path-expansion blocker was fixed in `40342bc`; review approved and was acknowledged. Non-blocking advisories R1-002, R1-003, and R2-001 were relayed to the user.

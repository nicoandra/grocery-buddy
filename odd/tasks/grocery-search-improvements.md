# Metro and Chez Duff Search Improvements
Purpose: improve Metro search fidelity and expose more trustworthy product details for Metro and Marchand Chez Duff.
Base: clean feature branch at `b584e4b`; no pre-existing worktree changes.

## Specs

### S1
“update the search to NOT use the quick search if possible.”

### S2
“show more info, both for metro and marchand duff”

### S3
“We need to improve the results we get from that search, and to improve what we show to the user.”

### S4
“So we need to update our documentation and progress.”

## Tasks
- T1 | S1, S3 | Route: use Metro's pinned full-search tool and preserve its returned products | Verification: `tests/test_metro.py` 18 passed | Commit: `f660650`
- T2 | S2, S3 | Route: expose available product details in human output for Metro and Chez Duff, with focused tests; preserve non-search command output | Verification: `tests/test_cli.py` 13 passed; product/cart-list differential and persistent output tests passed | Commit: `f660650`
- T3 | S4 | Route: reconcile and update progress, feasibility, and verification documentation | Verification: JSON parse, `git diff --check`, and full suite passed | Commit: `f660650`

## Log
- L1:
  ```
  commit our current state first.
  then, update the search to NOT use the quick search if possible. and show more info, both for metro and marchand duff
  ```
- L2: “Quantity is indeed 2. So we need to update our documentation and progress. It seems the \"metro search\" does not provide accurate information then. We need to improve the results we get from that search, and to improve what we show to the user. This is the next thing for us to do. What else should we do? What's next in the plan?”
- L3: Baseline check found a clean worktree at `b584e4b` (`feat(metro): add pickup store selection`), so no new pre-change commit was needed. Pinned Metro MCP source exposes `search_products(query, page=1, language=None)` returning query, page, total, and products. No source files were changed before this spec was created. The exact prior query/output containing `4022` is not preserved; treat its provenance as user-reported until documented from original output.
- L4: Test-first T1: the Metro full-search assertion failed while the adapter still called `quick_search` and truncated to three; after switching to pinned `search_products(query, page=1, language=fr)` and returning every product on the page, the focused test passed and `tests/test_metro.py` passed 18 tests.
- L5: Test-first T2: Metro/Duff search-detail CLI tests failed before search-only detail rendering. They passed after rendering the available normalized fields. A concise `product` command baseline also passed; a temporary comparison with base `b584e4b` confirmed unchanged stdout, stderr, and exit codes for `product` and `cart list` with populated details. `tests/test_cli.py` passed 13 tests; full suite passed 42 tests and 13 subtests.
- L6: User reports dedicated store 22/slot 15967105 setup and successful browser/MCP adds for `068100896343`, with quantity 2. User reports an earlier CLI search returned `4022`; browser search found no product, but the original query/output is not preserved. The earlier `4022` add HTTP 409 occurred before store selection, so it does not establish code invalidity. No live Metro search or cart mutation was made during this follow-up.
- L7: README, PROGRESS, FEASIBILITY, and `verification/results.json` now distinguish the user-reported outcomes from mock-only full-search implementation evidence. The store-flow native R3-001 correction validation remains unresolved; these search changes are not yet committed or natively reviewed.
- L8: Final checks after the persistent cart-list test passed: `.venv/bin/python -m json.tool verification/results.json`, `git diff --check`, and `.venv/bin/python -m pytest -q` (42 passed, 13 subtests). Independent verifier confirmed S1-S4 with no findings; package build was not verified because `build` and the backend module were unavailable, and no dependencies were installed.
- L9: Search follow-up tasks T1-T3 were committed together as `f660650` (`feat(search): use Metro full search and enrich details`). This is a local commit; no push occurred. Native assessment for this high-risk shared-output change is still pending.
- L10: Native review for `f660650` was approved and acknowledged. Its sole advisory was non-blocking: “Human-readable search prints catalog descriptions verbatim. A multiline description can place subsequent lines at the same indentation as genuine product rows, making catalog text look like a separate result. The baseline did not print descriptions in human-readable search. Indent every continuation line and escape terminal control characters before rendering.” No correction was opened.

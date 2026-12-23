# Documentation Audit
**Objective:** Revisit project documentation to ensure it is useful, valid, accurate, and relevant.
**Scope:** Documentation audit task specification; documentation-content edits follow this task.

## Specs

### S1 — Documentation audit
I want you to use it to revisit the documentation of this project so far; to ensure it's all useful, valid, accurate and relevant.

## Tasks

- T1 [S1] — Streamline and signpost `README.md` while preserving useful project orientation. Route: `README.md`. Commit: 6adf7bf
- T2 [S1] — Clarify path-specific Metro status and de-duplicate `FEASIBILITY.md`. Route: `FEASIBILITY.md`. Commit: 1596c3a
- T3 [S1] — Separate current state from milestone/history in `PROGRESS.md`. Route: `PROGRESS.md`. Commit: e3fedd7
- T4 [S1] — Split fixture inventory from offer interpretation in `tests/fixtures/metro_mcp/README.md`. Route: `tests/fixtures/metro_mcp/` (README, manifest, raw search fixture). Commit: 521d0ba

## Log

- L1 — I want you to use it to revisit the documentation of this project so far; to ensure it's all useful, valid, accurate and relevant.
- L2 — User-selected authorization: `Audit and fix docs`. Explorer audit found no urgent contradiction and four medium/low cognitive-design improvements: streamline/signpost the README, clarify path-specific Metro status and de-duplicate feasibility, separate current state from milestones/history, and split fixture inventory from offer interpretation. Historical ODD logs remain unchanged.
- L3 — T1: README streamlined and signposted; the current Metro claim was narrowly updated to one live captured query (13 results), with the raw fixture link preserved. The local link/anchor check and `git diff --check -- README.md` passed; work-unit commit `6adf7bf` was created.
- L4 — T2: FEASIBILITY evidence clarified: direct HTTP 403 distinguished from one live MCP query/page; duplicate acceptance summary removed in favor of the single 18-row-per-store capability matrix. `git diff --check` and 18/18 Metro plus 18/18 Duff row-count verification passed.
- L5 — T3: Current status/evidence and historical milestones were separated in `PROGRESS.md`; T3 local links and `git diff --check` passed. Work-unit commit: `e3fedd7`.
- L6 — T4: Fixture inventory and the known-offer caveat were separated; the raw MCP payload and manifest were committed with the docs as one linked fixture unit. Raw-vs-normalized values were checked; the README fixture link and `git diff --check` passed.

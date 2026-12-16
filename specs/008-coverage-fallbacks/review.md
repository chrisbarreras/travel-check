# Review: 008-coverage-fallbacks

## Round 1 (2026-12-16, reviewer: a new `feature-reviewer` agent, at de31f33)

**Verdict:** CHANGES REQUIRED (3 blocking, 5 should-fix, 4 nits).

**Checks the reviewer ran:**
- Pipeline: 690 tests, pyright and `schemas --check` pass. Ruff failed with 2 import-order errors.
- API: 175 tests, ruff, pyright and the OpenAPI check pass.
- Web: lint, typecheck, format, 1,303 tests, build, size, and 147 e2e, axe and keyboard tests pass.
- Read-only queries on the full database.

| # | Severity | Finding | Answer |
|---|---|---|---|
| 1 | BLOCKING | The pipeline's ruff check fails with 2 import-order errors | Fixed |
| 2 | BLOCKING | "On time" counted an arrival exactly 15 minutes late. The DOT and BTS standard (`ArrDel15`) counts it as late, and 49,149 flights on the full data were affected | Fixed: arrivals must be less than 15 minutes late. Unit cases cover +14 and +15, and the recount is written independently (`ArrDelay < 15`) |
| 3 | BLOCKING | A pair that meets only in reverse order was not announced as swapped | Fixed: `swapped` is set when the reverse order is used for the reason, and the page says so before giving it. API and component tests added |
| 4 | SHOULD-FIX | No tests at 4, 5, 29 and 30 days through the API and UI | Fixed: fixture records and itineraries at those sizes, with API and component assertions (no percentage below 30; a rate at 30) |
| 5 | SHOULD-FIX | The validator did not recount flight records | Fixed: `serve-search --validate` recounts every 50th record from the on-time data with an independent query |
| 6 | SHOULD-FIX | Reasons ignored the pipeline's own rules: same airline or a listed partner, the partner minimum connection time, and no return to the origin | Fixed: two new reasons, `returns_to_origin` and `airlines_not_paired`. The partner minimum applies to partner pairs. The parameters now come from the pipeline configuration at build time and are published in `meta.search`. D22 and the methodology are updated |
| 7 | SHOULD-FIX | Usual times used a median that breaks across midnight | Fixed: the usual time is the most frequent scheduled minute, with ties to the earliest. A unit case covers 23:50 and 00:10 |
| 8 | SHOULD-FIX | Missing tests: the new endpoints in the contract test, the keyboard step, the browse reverse link, `too_few`, the cancelled and excluded lines, and the "All N" link | Fixed: all added |
| 9 | NIT | The roadmap still listed `coverage-fallbacks` as remaining | Fixed |
| 10 | NIT | `fallback_check` counted not-in-data pairs as "covered"; `flight_numbers` and `flight_records` were not checked to agree | Fixed: skip reasons are counted separately, and the validator checks the two tables hold the same numbers |
| 11 | NIT | The `too_few` text named the wrong shortfall | Fixed: "too few similar connections or days" |
| 12 | NIT | The model did not enforce the status and small-sample rules | Fixed: the validator checks each record's status and small sample against the published minimum and floor, through the model built by `fallbacks.flight_record` |

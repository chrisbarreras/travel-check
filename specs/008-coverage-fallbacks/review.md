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

## Round 2 (2026-12-16, reviewer: a new `feature-reviewer` agent, at 486519a)

**Verdict:** CHANGES REQUIRED (1 blocking, 3 should-fix, 3 nits). Every automated check passed: pipeline 696 tests, API 193, web 1,327, and 148 Playwright tests.

| # | Severity | Finding | Answer |
|---|---|---|---|
| 1 | BLOCKING | The reason was worked out from each number's single most-flown leg. Numbers fly 6.4 legs on average, so flights that meet were told "do not meet" (84% of 300 pairs built to meet), and the alternatives used the wrong airports | Fixed: the reason is chosen from every leg of both numbers. Leg pairs that meet are preferred (asked order first, then reversed), then the most informative reason, then the most combined days. The alternatives use the chosen legs. A fixture number whose meeting leg is not its most-flown one is tested, and `fallback_check.py` now fails when a pair built to meet is reported as not meeting. FR-003, D26 and the methodology are updated |
| 2 | SHOULD-FIX | The API computes rates, Wilson ranges and reasons per request, against ADR-0017 and the methodology | Recorded: ADR-0018 states the exception. The API may compute presentation values (a count's share, the Wilson range in tenths, the reason) from stored counts, through the pipeline's own functions, in constant time per record. The methodology, FR-001 and FR-012 are updated. Precomputing them would add columns without changing any number |
| 3 | SHOULD-FIX | The 10-leg cap and "Showing N of M legs" were untested | Fixed: a fixture number with 12 legs; API and component tests |
| 4 | SHOULD-FIX | Alternatives in a dated lookup carried day fields for numbers nobody asked about | Fixed: an alternative's `connected_on_date` and `numbers_on_date` are null (data-model.md). Outside the period, it still carries its month history, labelled. API and component tests for dated not-covered lookups, inside and outside the period |
| 5 | NIT | Reasons ignored per-hub minimum connection times | Fixed: `min_connection_by_hub` is published in `meta.search` and applied as the builder applies it |
| 6 | NIT | research.md R4 said the reversed order is tried first | Fixed |
| 7 | NIT | US3 wording "insufficient data for a rate (10 days)" differs from the label | The spec now uses the site's label, "insufficient data (10 days)", which every rate on the site shares |

## Round 3 (2026-12-16, reviewer: a new `feature-reviewer` agent, at b5b300a)

**Verdict:** CHANGES REQUIRED (3 blocking, 3 should-fix, 2 nits). Every automated check it ran passed: pipeline 701 tests, API 197, web 1,331, and 148 Playwright tests.

| # | Severity | Finding | Answer |
|---|---|---|---|
| 1 | BLOCKING | A second flight that leaves before the first arrives was given a "usual layover" of up to 23 hours | Fixed: a new reason, `leaves_before_arrival`, states the gap and both times (D27). Durations are written as "3 h 29 min". Unit cases cover 13:54 then 10:25, one minute early, daytime and overnight waits, and crossings of midnight |
| 2 | BLOCKING | Rates without a definition: "worked" was undefined for alternatives and the hub figure, and the record did not say cancelled and diverted flights count as not on time | Fixed: "What “worked” means" shows whenever any such rate does, and the records carry "What “on time” means" with the exact rule. Component tests for each |
| 3 | BLOCKING | Flight-record facts ran together on screen, and the reference image had locked that in | Fixed: each fact has its own line. A browser test measures it, and a new reference image covers the not-covered result. The claim in validation.md that the references were checked by eye was wrong for this image and is corrected |
| 4 | SHOULD-FIX | "Usually returns" was said of legs a number rarely flies | Fixed: the wording no longer says "usually" there, and every reason states the legs compared and their scheduled days |
| 5 | SHOULD-FIX | The minimum sample was hard-coded, and the API used constants instead of the published parameters | Fixed: the minimum comes from the pipeline configuration, and the API reads `meta.search` throughout. A test changes the published minimum and checks the rate disappears |
| 6 | SHOULD-FIX | Itineraries at 4 and 30 days were untested | Fixed: fixture routes at both, with API and browse tests |
| 7 | NIT | The fixture counted a number more than once a day | Fixed: one flight per number, leg and day. The validator also rejects a record with more days than the period |
| 8 | NIT | A stale docstring said schema 1.1.0 | Fixed |

## Round 4 (2026-12-16, reviewer: a new `feature-reviewer` agent, at 98a168e)

**Verdict:** CHANGES REQUIRED (1 blocking, 1 should-fix, 2 nits). Every automated check it ran passed: pipeline 709 tests, API 201, web 1,348, and 149 Playwright tests.

| # | Severity | Finding | Answer |
|---|---|---|---|
| 1 | BLOCKING | A flight's usual departure and arrival were picked separately, so 7,051 records showed a pair that was never scheduled, some landing before taking off. This came from the round 1 fix | Fixed: the most frequent departure and arrival pair, with ties to the earliest. The failing tests were written first. `serve-search --validate` now checks every record's times against the on-time data, not a sample |
| 2 | SHOULD-FIX | No link to the full browse list at 5 or fewer alternatives (FR-007) | Fixed: the link always shows. Component test for a pair with 2 |
| 3 | NIT | No published itinerary is below the minimum, but the README described thin itineraries as live | Fixed: the README names flights seen on too few days, and US3 says that no current itinerary is thin |
| 4 | NIT | The spec, research and D19 still had the old on-time rule | Fixed |

## Round 5 (2026-12-16, reviewer: a new `feature-reviewer` agent, at fe46c78)

**Verdict:** CHANGES REQUIRED (2 blocking, 1 nit). Every automated check it ran passed: pipeline 711 tests, API 201, web 1,349, 149 Playwright tests, and 165 in the pinned container with the visual comparisons.

| # | Severity | Finding | Answer |
|---|---|---|---|
| 1 | BLOCKING | Cancelled and diverted counts were shown for flights seen on fewer than 5 days (1,677 records) | Fixed: no outcome is shown below the floor. The rule for 5 to 29 days is now explicit (D28). Fixture records and component tests for both |
| 2 | BLOCKING | The record of the compared leg was missing when a number flies more than 10 legs (36% of sampled uncovered pairs) | Fixed: the compared legs, then the matched ones, are always among the 10 shown. `fallback_check.py` fails when a compared leg is missing. API and component tests on a 12-leg number whose last leg is the one compared |
| 3 | NIT | An early arrival then an evening departure was described as leaving first | Fixed: it is a long wait unless the first flight lands after midnight |

## Round 6 (2026-12-16, reviewer: a new `feature-reviewer` agent, at b25d781)

**Verdict:** CHANGES REQUIRED (2 blocking, 1 should-fix). Every automated check it ran passed: pipeline 713 tests, API 203, web 1,355, 149 Playwright tests, and 165 in the pinned container.

| # | Severity | Finding | Answer |
|---|---|---|---|
| 1 | BLOCKING | The "other direction is covered" link vanished before a click or Tab could reach it | Fixed: the message is no longer part of the suggestion popup and stays on the page. Browser tests click the link, reach it by Tab and open it with Enter. They failed before the fix |
| 2 | BLOCKING | A short flight into an earlier time zone was treated as landing after midnight (UA5723 leaves at 6:05 am and lands at 6:03 am), which gave a false reason | Fixed: only a step back of more than 12 hours counts as midnight. Unit case from the real flight |
| 3 | SHOULD-FIX | No browser test covered the US4 message, although T019 was ticked | Fixed: e2e, keyboard and axe tests at 360 and 1280 px. validation.md says so |

Also fixed: the field said "No covered airport matches" while the airport list was still loading, and "From" said nothing when no departure airport matched.

## Round 7 (2026-12-16, reviewer: a new `feature-reviewer` agent, at 470908f)

**Verdict:** APPROVE (0 blocking, 1 should-fix, 4 nits). Every automated check passed: pipeline 714 tests, API 203, web 1,357, 154 Playwright tests, and 170 in the pinned container. The reviewer also re-ran the validator, SC-001 and the benchmark (highest 95th percentile 89.7 ms) on the full data, and probed 800 new pairs without a wrong result.

| # | Severity | Finding | Answer |
|---|---|---|---|
| 1 | SHOULD-FIX | The browse message about an uncovered pair was not announced to screen readers | Fixed: it is in a live region that is always on the page. Component test added |
| 2 | NIT | Overnight arrivals from Hawaii read as a long wait instead of an early departure | Stated in the methodology: both statements are true |
| 3 | NIT | data-model.md did not match two published models | Fixed |
| 4 | NIT | ADR-0018's cost condition did not cover comparing two numbers' legs | Fixed |
| 5 | NIT | A thin itinerary could be suggested as an alternative | Fixed: only itineraries with a rate are suggested (D29). API test added |

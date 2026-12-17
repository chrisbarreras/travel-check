# Validation: More Data

Run on 2026-12-17 on the full data (commit 0647a33 built it; database content `eff72515c65e`).

| Check | Result |
|---|---|
| Pipeline tests | 723 unit and 36 integration tests passed; ruff and pyright clean |
| API tests | 238 passed; pyright clean |
| Unit and component tests (web) | 1,482 passed |
| Browser tests in the pinned container | 211 passed (210 in the last full run, whose one failure was the screenshot of the changed method page; it was looked at and updated) |
| Published data in the browser | 13 passed: the landing comparison and the 12 example routes, each with its figures |
| First view | Data 24.0 KB compressed (budget 150 KB); offline copy 684.4 KB (800) |

## Success criteria

| Criterion | Result | Evidence |
|---|---|---|
| SC-001: 60% of one day's flights known on 30 days or more | **Met** | 66.4% of the 21,873 flights scheduled on 2026-10-14 (33.7% with the old data) |
| SC-002: 200,000 one-stop trips | **Missed by 2.3%** | 195,364 on 28,404 pairs, a third more than before (146,444). See below |
| SC-003: under 1 GB and 512 MB | **Met** | Database 276 MB. Memory peaked at 335 MB after 4,830 requests, six at a time, in the production container limited to 512 MB. It was 459 MB before the cache was halved (D54) |
| SC-004: 95% of every kind of request within 100 ms | **Met** | Slowest kinds: the airport list 87.7 ms, three flights that form no trip 78.5 ms, two flights with no covered connection 73.3 ms. The last took 100.5 ms before D52 |
| SC-005: recounts agree | **Met** | One stop: 900 sampled trips recounted from the flight rows, 300 of them with days left out, no difference. Two stops: the recount of `serve-search --validate`, no difference |
| SC-006: no old period for current results | **Met** | Searched in the documents, the site and the service, and again after review round 2 found old airline figures in the methodology. What remains is Phase 0's own report and the period of the ticket sample |

Also checked: a lookup of each trip's most common flight numbers finds it, for all 195,364 (`lookup_coverage.py`); 964 pairs of flights that form no trip all get a reason and both records (`fallback_check.py`). D52's faster lookup gives the same answers as the code before it on 1,600 lookups.

## Why coverage is below the goal

The goal was an estimate on the old year's schedules. American rebuilt its schedule at Dallas/Fort Worth and Charlotte in January 2026, and at Charlotte again in August and October: 33% to 43% of its departures moved to another time between two months, against about 10% in a usual month. Trips that existed for only part of the year do not connect on 60% of its days, so they are left out. Its trips through Dallas/Fort Worth fell from 43,760 to 26,576. Delta's through Atlanta, with stable schedules, rose from 50,389 to 54,838.

A bug could also have caused this, so every trip through three airports was listed again from the flight rows by separate code, with the published rules. It found exactly the trips in the database: LGA 1,920, CLT 9,035, DFW 26,576; none missing, none extra.

Two-stop trips fell for the same reason, from 10,289 to 7,729.

## Run time

The stages before `serve` took 56 minutes, over the 30-minute limit that Phase 1 set for itself (SC-008 of specs/001), and the manifest records it. Trips are now built through 95 airports instead of 7, and test suites ran at the same time. `serve` took 5 h 48 min (1 h 32 min before). Duration is not a requirement of this feature, but a regular data refresh will need it shorter.

## Tests and the published examples

The example routes changed, and about 700 tests named their trips. Tests now use a fixed copy of example files, and the published files have their own checks (D53).

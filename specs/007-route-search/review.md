# Review: 007-route-search

## Round 1 (2026-12-15, reviewer: a new `feature-reviewer` agent, at 78df188)

**Verdict:** CHANGES REQUIRED (6 blocking, 6 should-fix, 4 nits).

**Checks the reviewer ran:**
- Pipeline: unit tests (608), the serve-search and serve-stage integration tests, ruff, pyright and `schemas --check`.
- API: 155 tests, ruff, pyright and the OpenAPI check.
- Web: lint, typecheck, format, 1,282 tests, build, size, and 138 e2e, a11y and keyboard tests.
- Read-only probes on the fixture and on the full local database.

### Findings and answers

| # | Severity | Finding | Answer |
|---|---|---|---|
| 1 | BLOCKING | A dated lookup said "did not connect" when only the flight number differed that day. 269 of 279 sampled cases on the full data said so on days that did connect | Fixed in round 1 fixes: `connected_on_date` now comes from the paired-day mask alone. A new per-match field, `numbers_on_date`, says whether the asked numbers flew that day. The page words each case separately. Tests cover an old number after the change, with a date |
| 2 | BLOCKING | A one-number dated lookup of an outbound flight took the previous day's connection | Fixed: each itinerary records its outbound flight's day offset (`out_day_offset`), derived from its usual schedule. Lookups use it instead of "that day or the next". Tests: DL8002 on day 300, and the overnight fixture |
| 3 | BLOCKING | The lock still names the schema-1.0.0 database, which the new API refuses | Fixed before merging: the database was published and `api/data.lock.json` committed (T034). An API test now checks that the lock's schema version equals `SCHEMA_VERSION` |
| 4 | BLOCKING | SC-002 was unverified on the full data, but the methodology claimed it. The `*` rule counted capped matches as found | Fixed: `lookup_coverage.py` checks every itinerary against the lookup's full, uncapped match list (no `*` rule), over all 146,444. The result is in validation.md |
| 5 | BLOCKING | No Retry when search is unavailable (FR-014) | Fixed: Retry on the lookup's unavailable state and on the airport list's. Component and e2e tests assert it |
| 6 | BLOCKING | "From" offered airports with no covered departures (FR-001) | Fixed: "From" lists only airports with covered arrivals. Test added |
| 7 | SHOULD-FIX | Years after airline names were read as flight numbers | Fixed: a 4-digit 1900–2099 number after a name is read only after "flight" or "#". Negative fixtures added |
| 8 | SHOULD-FIX | A year outside 2000–2100 showed "Search is unavailable" | Fixed: the paste box and the link apply the API's year range and name the date |
| 9 | SHOULD-FIX | `/check/` stayed in the address after moving on | Fixed: selections write the site's own path, and `/check` without `flights` is not a lookup |
| 10 | SHOULD-FIX | tasks.md named test files that do not exist; gaps: axe on waking and unavailable, version mismatch, dated one-number tests | Fixed: task text corrected to the real files. Axe now covers the waking, unavailable and `not_on_date` states. Version mismatch is treated as unavailable, as for routes (feature 006), and recorded in the task. Dated one-number tests added |
| 11 | SHOULD-FIX | The web smoke test does not check `/check` | Fixed: the live smoke test that `web/scripts/smoke.mjs` runs (`web/tests/smoke/live.spec.ts`) opens `/check?…` and `/check/?…`. It also found the landing heading by its id, because the page now has two level-2 headings |
| 12 | NIT | Hard-coded "July 2024 to June 2025" in the UI | Fixed: the text comes from the data's period |
| 13 | NIT | The codeshare fixture reads a one-flight sentence as two flights | Kept, as intended: the paste box reads every number in order (D3). The lookup then says AF 3584 is not in the data and suggests the operating number, which is the behavior this fixture guards. The fixture's name now says so |
| 14 | NIT | The benchmark skips dated and no-connection lookups | Fixed: both added. The no-connection path was over the local limit (95th percentile 132 ms). Each lookup now reads every number's slots and itineraries once and builds only the 50 models it returns: 76.9 ms (validation.md) |
| 15 | NIT | `/check` is a public address form without an ADR | Fixed: an addendum to ADR-0010 |

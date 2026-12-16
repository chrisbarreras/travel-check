# Validation: Coverage Fallbacks

Measured 2026-12-16 on the owner's machine, after review rounds 1 to 4 (on time below 15 minutes late, usual times as the most frequent departure and arrival pair, the builder's pairing rules, reasons chosen from every leg), (one DuckDB thread), on the published database (data version `0.1.0+c3ce1fce22d2+d16a5fb9d76b+6f7121176268`, unchanged).

## Search tables on the full data (T015)

| Measure | Value |
|---|---|
| `serve-search` | 343 s, with browser tests running alongside |
| `flight_records` | 222,038 rows |
| `hub_pools` | 103 rows, of at most 7 hubs × 5 bands × 3 times of day |
| `serve-search --validate` | no problems: every search row against its document, every record within its days with its status and small sample, `flight_numbers` = `flight_records` numbers, every hub pool against a recount, and every 50th record (4,441) against an independent recount of the on-time data. Every record's usual times are a schedule that leg flew, and none was flown more often |
| Content digest | `1309f9443726…` |

## SC-001: every uncovered pair gets a reason and both records (T016)

`api/scripts/fallback_check.py <database>`. Half the pairs were random numbers and half were built to meet at an airport.

| Result | Count |
|---|---|
| Pairs checked | 994 |
| Skipped: they form a covered itinerary | 6 |
| `hub_not_analyzed` | 361 |
| `no_meeting_airport` | 336, all from the random half: no pair built to meet is reported as not meeting (the check fails otherwise, review round 2) |
| `airlines_not_paired` | 136 |
| `layover_outside_limits` | 43 |
| `leaves_before_arrival` | 35 |
| `not_sold_or_rare` | 78 |
| `returns_to_origin` | 5 |
| Failures | 0 |

## SC-004: response times (T017)

`api/scripts/benchmark.py <database> --search`, locally. The limit is a 95th percentile of 100 ms.

| Request | Requests | Median | 95th percentile | Maximum |
|---|---|---|---|---|
| `/v1/airports` | 5 | 6.6 ms | 47.2 ms | 47.2 ms |
| Lookup, two numbers | 200 | 26.7 ms | 44.4 ms | 63.3 ms |
| Lookup, not covered: reason, records, pool, alternatives | 100 | 30.5 ms | 80.7 ms | 105.1 ms |
| Lookup, one number (with records) | 200 | 31.7 ms | 63.1 ms | 95.4 ms |
| Lookup, dated | 100 | 26.3 ms | 47.0 ms | 58.3 ms |
| Lookup, no covered connection (random pairs) | 50 | 65.0 ms | 94.7 ms | 146.4 ms |
| Lookup, number not in the data | 50 | 6.9 ms | 8.7 ms | 9.5 ms |

## Publish (T018)

- **Release:** `data-0.1.0-c3ce1fce22d2-d16a5fb9d76b-6f7121176268-c1309f9443726`
- **Database sha256:** `2a4d24ae6df1…`
- **Schema:** 1.2.0, recorded in `api/data.lock.json`

## Browser checks

- Vitest: 1,357 tests.
- Playwright: 154 e2e, axe and keyboard tests. Since review round 6 they include the browse message for an uncovered pair, with its link clicked and opened by keyboard; before that, no browser test covered it. Axe covers the not-covered result with its hub figure and records, and a thin flight record.
- Visual references: updated in the pinned container. Correction: up to review round 3 this line said they were checked by eye, but the changed lookup image had not been opened, and it showed flight-record text running together. Since round 3, both search lookup images (found, and not covered) were opened and read, and a browser test checks that each fact of a record is on its own line.

## Plausibility check after review round 4

- **Usual times:** no flight record has a departure and arrival pair that was never scheduled (7,051 had before the fix). `DL3847` MSP–GTF reads 6:55 pm to 8:32 pm.
- **Lookups:** 3,000 fresh pairs, a third of them with a date. None had a layover over 12 hours, alternatives for another route, or a round trip under another reason.

## The real page on the real data, after review round 5

The built page was run against the API on the full database, and the results of 7 lookups were read, the reviewers' examples included. The reasons, times and compared legs were right. Three problems no review had raised were fixed:
- shares that round to 0% now read "under 1%" (live since feature 007);
- the hub figure's sample is given as scheduled connections, with thousands separators, not as days;
- a flight's own record comes before the long list of itineraries that use it.

## Live (T022, 2026-12-16)

PR #22 was merged as c7f2c72. The API and the site deployed.

- **Site:** the live smoke test passed. Five lookups and a browse of LIT to Dallas were then run on the live page with the real service: the reasons, times, compared legs, hub figures and hub facts match the local results, with no console errors. Answers took 0.3 to 0.9 s once awake, and 4 s for the first.
- **API deploy run:** marked failed, although the new image was live and correct. The smoke check expected LGA–LIT not to be covered, which holds on the test fixture only; the published data covers both directions. The check now compares coverage with the route list. Run against the live API, it passes: coverage 94 ms, a found lookup 107 ms, airports 96 ms.

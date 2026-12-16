# Validation: Coverage Fallbacks

Measured 2026-12-16 on the owner's machine, after review rounds 1 to 3 (on time below 15 minutes late, usual times as the most frequent minute, the builder's pairing rules, reasons chosen from every leg), (one DuckDB thread), on the published database (data version `0.1.0+c3ce1fce22d2+d16a5fb9d76b+6f7121176268`, unchanged).

## Search tables on the full data (T015)

| Measure | Value |
|---|---|
| `serve-search` | 236 s |
| `flight_records` | 222,038 rows |
| `hub_pools` | 103 rows, of at most 7 hubs × 5 bands × 3 times of day |
| `serve-search --validate` | no problems: every search row against its document, every record within its days with its status and small sample, `flight_numbers` = `flight_records` numbers, every hub pool against a recount, and every 50th record (4,441) against an independent recount of the on-time data |
| Content digest | `1d4a46e99edb…` |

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
| `/v1/airports` | 5 | 6.9 ms | 44.4 ms | 44.4 ms |
| Lookup, two numbers | 200 | 24.7 ms | 38.3 ms | 57.5 ms |
| Lookup, not covered: reason, records, pool, alternatives | 100 | 29.3 ms | 67.6 ms | 91.9 ms |
| Lookup, one number (with records) | 200 | 28.9 ms | 61.1 ms | 94.1 ms |
| Lookup, dated | 100 | 24.6 ms | 40.4 ms | 57.9 ms |
| Lookup, no covered connection (random pairs) | 50 | 60.6 ms | 91.0 ms | 110.0 ms |
| Lookup, number not in the data | 50 | 6.9 ms | 8.4 ms | 8.9 ms |

## Publish (T018)

- **Release:** `data-0.1.0-c3ce1fce22d2-d16a5fb9d76b-6f7121176268-c1d4a46e99edb`
- **Database sha256:** `2ae9aad2dcb9…`
- **Schema:** 1.2.0, recorded in `api/data.lock.json`
- **After review round 3:** the tables were rebuilt and validated again. The content digest is the same, so the published release and the lock stay. The local file's sha256 can differ from the lock's, because a DuckDB file's bytes are not reproducible; the content digest is.

## Browser checks

- Vitest: 1,348 tests.
- Playwright: 149 e2e, axe and keyboard tests. Axe covers the not-covered result with its hub figure and records, and a thin flight record.
- Visual references: updated in the pinned container. Correction: up to review round 3 this line said they were checked by eye, but the changed lookup image had not been opened, and it showed flight-record text running together. Since round 3, both search lookup images (found, and not covered) were opened and read, and a browser test checks that each fact of a record is on its own line.

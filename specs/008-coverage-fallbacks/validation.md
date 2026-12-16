# Validation: Coverage Fallbacks

Measured 2026-12-16 on the owner's machine, after review round 1 (on time below 15 minutes late, usual times as the most frequent minute, the builder's pairing rules), (one DuckDB thread), on the published database (data version `0.1.0+c3ce1fce22d2+d16a5fb9d76b+6f7121176268`, unchanged).

## Search tables on the full data (T015)

| Measure | Value |
|---|---|
| `serve-search` | 164 s |
| `flight_records` | 222,038 rows |
| `hub_pools` | 103 rows, of at most 7 hubs × 5 bands × 3 times of day |
| `serve-search --validate` | no problems: every search row against its document, every record within its days with its status and small sample, `flight_numbers` = `flight_records` numbers, every hub pool against a recount, and every 50th record (4,441) against an independent recount of the on-time data |
| Content digest | `7dc57f6a71db…` |

## SC-001: every uncovered pair gets a reason and both records (T016)

`api/scripts/fallback_check.py <database>`. Half the pairs were random numbers and half were built to meet at an airport.

| Result | Count |
|---|---|
| Pairs checked | 994 |
| Skipped: they form a covered itinerary | 6 |
| `no_meeting_airport` | 920 |
| `hub_not_analyzed` | 38 |
| `airlines_not_paired` | 16 |
| `layover_outside_limits` | 12 |
| `returns_to_origin` | 4 |
| `not_sold_or_rare` | 4 |
| Failures | 0 |

## SC-004: response times (T017)

`api/scripts/benchmark.py <database> --search`, locally. The limit is a 95th percentile of 100 ms.

| Request | Requests | Median | 95th percentile | Maximum |
|---|---|---|---|---|
| `/v1/airports` | 5 | 6.4 ms | 46.7 ms | 46.7 ms |
| Lookup, two numbers | 200 | 24.3 ms | 39.7 ms | 62.8 ms |
| Lookup, not covered: reason, records, pool, alternatives | 100 | 29.3 ms | 69.2 ms | 91.0 ms |
| Lookup, one number (with records) | 200 | 28.8 ms | 59.9 ms | 87.6 ms |
| Lookup, dated | 100 | 24.5 ms | 39.7 ms | 57.9 ms |
| Lookup, no covered connection (random pairs) | 50 | 63.2 ms | 90.4 ms | 106.7 ms |
| Lookup, number not in the data | 50 | 6.8 ms | 9.8 ms | 11.1 ms |

## Publish (T018)

- **Release:** `data-0.1.0-c3ce1fce22d2-d16a5fb9d76b-6f7121176268-c7dc57f6a71db`
- **Database sha256:** `bc87e52050ba…`
- **Schema:** 1.2.0, recorded in `api/data.lock.json`

## Browser checks

- Vitest: 1,327 tests.
- Playwright: 148 e2e, axe and keyboard tests. Axe covers the not-covered result with its hub figure and records, and a thin flight record.
- Visual references: updated in the pinned container and checked by eye.

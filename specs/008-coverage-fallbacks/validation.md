# Validation: Coverage Fallbacks

Measured 2026-12-16 on the owner's machine (one DuckDB thread), on the published database (data version `0.1.0+c3ce1fce22d2+d16a5fb9d76b+6f7121176268`, unchanged).

## Search tables on the full data (T015)

| Measure | Value |
|---|---|
| `serve-search` | 140 s |
| `flight_records` | 222,038 rows |
| `hub_pools` | 103 rows, of at most 7 hubs × 5 bands × 3 times of day |
| `serve-search --validate` | no problems: every search row against its document, every record within its days, every hub pool against a recount |
| Content digest | `4aa32a224164…` |

## SC-001: every uncovered pair gets a reason and both records (T016)

`api/scripts/fallback_check.py <database>` took 34 s. Half the pairs were random numbers and half were built to meet at an airport.

| Result | Count |
|---|---|
| Pairs checked | 994 (6 skipped because they form a covered itinerary) |
| `no_meeting_airport` | 919 |
| `hub_not_analyzed` | 43 |
| `layover_outside_limits` | 24 |
| `not_sold_or_rare` | 8 |
| Failures | 0 |

## SC-004: response times (T017)

`api/scripts/benchmark.py <database> --search`, locally. The limit is a 95th percentile of 100 ms.

| Request | Requests | Median | 95th percentile | Maximum |
|---|---|---|---|---|
| `/v1/airports` | 5 | 9.7 ms | 57.5 ms | 57.5 ms |
| Lookup, two numbers | 200 | 25.9 ms | 38.3 ms | 59.3 ms |
| Lookup, not covered: reason, records, pool, alternatives | 100 | 30.8 ms | 72.3 ms | 98.3 ms |
| Lookup, one number (with records) | 200 | 30.7 ms | 63.4 ms | 103.8 ms |
| Lookup, dated | 100 | 25.8 ms | 43.3 ms | 61.5 ms |
| Lookup, no covered connection (random pairs) | 50 | 63.7 ms | 94.8 ms | 111.5 ms |
| Lookup, number not in the data | 50 | 7.6 ms | 9.1 ms | 9.7 ms |

## Publish (T018)

- **Release:** `data-0.1.0-c3ce1fce22d2-d16a5fb9d76b-6f7121176268-c4aa32a224164`
- **Database sha256:** `9ee32618e8f4…`
- **Schema:** 1.2.0, recorded in `api/data.lock.json`

## Browser checks

- Vitest: 1,303 tests.
- Playwright: 147 e2e, axe and keyboard tests. Axe covers the not-covered result with its hub figure and records, and a thin flight record.
- Visual references: updated in the pinned container and checked by eye.

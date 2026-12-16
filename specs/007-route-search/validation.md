# Validation: Route Search

Measured 2026-12-15 on the owner's machine (Windows 11, one DuckDB thread), on the published database of feature 006 (data version `0.1.0+c3ce1fce22d2+d16a5fb9d76b+6f7121176268`).

## Search tables on the full data (T030)

The local database's sha256 equalled `api/data.lock.json` before the step (`d10997cf…e0dc6`).

| Measure | Value |
|---|---|
| `flight-pipeline serve-search` | 142 s |
| `flight_numbers` | 34,430 rows (every airline and number in the period) |
| `flight_slots` | 34,008 rows (numbers on the 6,033 slots of covered itineraries; research R3 estimated up to 0.3 million before only covered slots were kept) |
| `search_itineraries` | 146,444 rows, one per covered itinerary |
| Database size | 238.0 MB, unchanged to the megabyte (DuckDB reused free blocks) |
| `serve-search --validate` (every row against its document, every mask) | no problems, 203 s |
| Data version | unchanged |

## Response times (T031, SC-004)

`api/scripts/benchmark.py <database> --search`, local, one DuckDB thread, measured while another process was also reading the database. The local limit is a 95th percentile of 100 ms (research R9).

| Request | Requests | Median | 95th percentile | Maximum |
|---|---|---|---|---|
| `/v1/airports` (first one builds the response) | 5 | 9.8 ms | 59.2 ms | 59.2 ms |
| Lookup, two numbers | 200 | 23.2 ms | 38.0 ms | 71.6 ms |
| Lookup, one number | 200 | 29.9 ms | 65.7 ms | 123.8 ms |
| Lookup, number not in the data | 50 | 7.3 ms | 8.4 ms | 8.9 ms |
| Route documents (`--sample 500`, regression check) | 501 | 7.7 ms | 10.1 ms | 16.8 ms |

## Lookup coverage (T032, SC-002)

`api/scripts/lookup_coverage.py <database>`: pending (see below).

## Browser checks

- Vitest: 1,282 tests, including the 12 real-world paste fixtures (SC-005).
- Playwright in the pinned container (`npm run test:browser:docker`): 153 tests: e2e, visual, axe and keyboard, including the search states (SC-006, SC-007).
- Bundle: first-view scripts 110.9 kB gzip (limit 150 kB).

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

`api/scripts/benchmark.py <database> --search` on the rebuilt database (with `out_day_offset`), after the review round 1 changes, which cache each lookup's reads and build only the returned models. Run locally with one DuckDB thread. The local limit is a 95th percentile of 100 ms (research R9).

| Request | Requests | Median | 95th percentile | Maximum |
|---|---|---|---|---|
| `/v1/airports` (the first request builds the response) | 5 | 7.7 ms | 43.8 ms | 43.8 ms |
| Lookup, two numbers | 200 | 20.6 ms | 33.8 ms | 54.7 ms |
| Lookup, one number | 200 | 28.0 ms | 57.0 ms | 91.0 ms |
| Lookup, two numbers with a date in the period | 100 | 20.4 ms | 37.9 ms | 56.8 ms |
| Lookup, no covered connection (both one-number lists) | 50 | 47.7 ms | 76.9 ms | 106.0 ms |
| Lookup, number not in the data | 50 | 6.5 ms | 7.8 ms | 9.1 ms |
| Route documents (`--sample 500`, regression check) | 501 | 7.7 ms | 10.1 ms | 16.8 ms |

Before the caching, the "no covered connection" lookup's 95th percentile was 132 ms. An `OR` query over both slot columns was also tried; it skipped the indexes and doubled the two-number median, so it was dropped.

## Lookup coverage (T032, SC-002)

`api/scripts/lookup_coverage.py <database>` uses the lookup's own matching, without the 50-row cap of a response. Each itinerary is looked up by the number its inbound slot carried on the most days, then the number its outbound slot carried on the most days.

- Itineraries: 146,444.
- Found by their most common numbers: 146,444 (all).
- Run time: 40 min 47 s.

## Publish (T034)

`serve-search` was rerun after review round 1 added `out_day_offset`. It took 178 s, and the full validation found no problems.

- **Content digest:** `ee0e95c8da80…`
- **Database sha256:** `6590da860c8e…`, 249,573,376 bytes.
- **Uploaded with `publish_data.py`** to the private data repository as release `data-0.1.0-c3ce1fce22d2-d16a5fb9d76b-6f7121176268-cee0e95c8da80` (decision D13).
- **`api/data.lock.json`** records schema version 1.1.0.

## Browser checks

- Vitest: 1,291 tests, including the 12 real-world paste fixtures and the negative cases (SC-005).
- Playwright: 142 e2e, axe and keyboard tests, including the search waking, unavailable and Retry states (SC-006, SC-007). The visual references were updated in the pinned container and checked by eye.
- Bundle: first-view scripts 110.9 kB gzip (limit 150 kB).

## Live (T038, 2026-12-16)

PR #21 was merged as 6ad62df, and both deploy runs passed.

**API smoke check** (`api-deploy`, https://travel-check-api.onrender.com):

| Check | Result |
|---|---|
| Health | data version `0.1.0+c3ce1fce22d2+d16a5fb9d76b+6f7121176268` |
| Route list | 24,297 routes in 1,629 ms |
| LIT-LGA | 36 itineraries in 304 ms |
| `/v1/airports` | 255 airports in 372 ms |
| `/v1/lookup?flights=DL1565,DL557` | found in 122 ms |
| `/v1/lookup?flights=ZZ9999` | not in the data, in 77 ms |

**Site smoke check** (`web-deploy`): the landing figures, `./check?flights=DL988,DL1497` and `./check/?flights=DL988,DL1497` all pass. GitHub Pages answers `/check?…` with a 301 to `/check/?…` and keeps the query.

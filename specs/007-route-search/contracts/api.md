# Contract: Search endpoints (extends specs/006 contracts/api.md)

**Feature**: [../spec.md](../spec.md) · **Models**: [../data-model.md](../data-model.md)

Everything in feature 006's API contract still applies:
- the `X-Data-Version` header;
- gzip when accepted;
- CORS for the site's origin only;
- `ApiError` bodies;
- 503 `starting` before the database is open;
- the request limits.

Both new endpoints count against the "other requests" limit (120 a minute, 3,000 an hour per client).

## `GET /v1/airports`

**200** `AirportList`, served from a response built once at startup.
- Headers: `Cache-Control` as for route documents, and `ETag` (the sha256 of the bytes). A matching `If-None-Match` gets a 304.

**Errors**: none beyond the shared ones.

## `GET /v1/lookup`

> `connected_on_date` was replaced by `on_date` in feature 011: see [its contract](../../011-more-data/contracts/api.md).

| Parameter | Rules | On failure |
|---|---|---|
| `flights` | 1 or 2 comma-separated numbers, each `^[A-Z0-9]{2}[0-9]{1,4}$` after upper-casing and removing leading zeros from the number | 400 `bad_request`: "flights must be one or two flight numbers such as DL988" |
| `date` | optional. ISO `YYYY-MM-DD`, any year from 2000 to 2100 | 400 `bad_request` |

**200** `Lookup`, with `Cache-Control: public, max-age=3600` and an `ETag`.

| Case | `outcome` | `matches` | Other fields |
|---|---|---|---|
| Two numbers on a covered itinerary, with no date or the date outside the period | `found` | the itineraries, with `legs` for both numbers | `month` set when the date is outside the period |
| Two numbers, a date in the period, at least one match was scheduled to connect that day | `found` | those whose flights carried the numbers that day, or every match when none did (D18) | `connected_on_date` from the paired days; `numbers_on_date` per match |
| Two numbers, a date in the period, no match was scheduled to connect that day | `not_on_date` | as above | `connected_on_date: false`; `numbers_on_date` per match |
| Two numbers that form a covered itinerary only in reverse order, or, with a date, that flew a covered one that day only in reverse order | as above | the reversed matches | `swapped: true` |
| One number used by covered itineraries | `found` | at most 50, in either role | `total_matches` |
| A number with `in_data` false and no matches | `number_not_in_data` | empty | |
| All numbers in the data, no covered itinerary | `no_covered_connection` | empty | `using_either`: at most 50 |

**Determinism**: the same query on the same database gives the same bytes. The order is rate descending (insufficient data last), then paired days descending, then `itinerary_id`.

**Performance**: SC-004. The local benchmark target is a 95th percentile of at most 100 ms (research R9).

## Tests (api/tests)

- `test_airports.py`:
  - the shape and order;
  - the destinations equal the `routes` table;
  - the ETag and 304;
  - the limit kind.
- `test_lookup.py`, on the fixture database: one case per row above, plus:
  - bad parameters;
  - leading zeros and lower case;
  - a date at the period's edges;
  - an overnight outbound;
  - the 50-row cap;
  - determinism.
- `test_contract.py`: both responses validate against the generated OpenAPI schema.

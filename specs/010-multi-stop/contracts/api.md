# API Contract: Trips with Two Stops

Three read-only endpoints. Errors, caching, request limits and the data version header are those of features 006 and 007. No existing endpoint changes (FR-010): `/v1/lookup` still takes one or two flights.

| Request | Answer |
|---|---|
| `GET /v1/two-stop/lookup?flights=DL988,DL1497,DL520&date=2025-03-14` | `TwoStopLookup`. `date` is the first flight's departure date, optional |
| `GET /v1/two-stop/routes/LIT-ANC` | `TwoStopRoute`. A pair without trips: 200 with an empty list |
| `GET /v1/two-stop/airports` | `AirportList`: the airports of two-stop trips, each with the arrivals it reaches with two stops |

**Lookup order:** the asked order first; when it finds nothing, the other orders. With a date, the first order in which a covered trip flew under these numbers that day (specs/011 review round 6). `travel_order` then gives the order flown.

**Outcomes**

| `outcome` | When |
|---|---|
| `found` | Trips used these numbers. With a date in the period, at least one of them was scheduled to connect that day, or is partly outside the data, so that this is not known |
| `not_on_date` | Trips used these numbers, but none was scheduled to connect that day |
| `no_covered_trip` | All three numbers are in the data, but no covered trip used them |
| `number_not_in_data` | One or more numbers are not in the data, and no trip was found |

With a date in the period, trips whose flights carried the asked numbers that day are preferred. If there are none, every match is returned with `numbers_on_date: false`.

Each match's `on_date`, for a date in the period:

| `on_date` | The trip on that day |
|---|---|
| `connected` | Was scheduled to connect, and is counted |
| `not_counted` | Was scheduled to connect, but a flight's recorded times are missing or inconsistent |
| `outside_data` | A later flight is dated after the data ends or, from Guam, before it starts, so nothing is known |
| `not_connected` | Was not scheduled to connect |

**Errors:** 400 for anything but three readable flight numbers, an unreadable date or pair; 429 and 503 as elsewhere.

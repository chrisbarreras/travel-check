# Data Model: Route Search

**Feature**: [spec.md](spec.md) · **Research**: [research.md](research.md)

The response models are Pydantic models in `pipeline/src/flight_pipeline/api_models.py`, beside the feature 006 models, and are the only definition (constitution IV). The JSON Schema, the OpenAPI document and the TypeScript types are generated from them. `Rate`, `MonthRate`, `AirportInfo`, `DataPeriod` and `DataVersion` are the existing models, unchanged.

## API response models

### CoveredAirport

| Field | Type | Rules |
|---|---|---|
| `code` | `Iata` | |
| `name` | str | non-empty |
| `city` | str | non-empty |
| `destinations` | list[`Iata`] | sorted and unique. The covered arrivals from this airport, which may be empty for an airport that is only an arrival. Never contains `code` |

### AirportList

| Field | Type | Rules |
|---|---|---|
| `data_version` | `DataVersion` | |
| `period` | `DataPeriod` | |
| `airports` | list[`CoveredAirport`] | sorted by `code` and unique. Every destination code is itself listed. Only airports that start or end a covered route are included (hubs that are never an end are left out) |

### FlightRef

One flight number as read and normalized.

| Field | Type | Rules |
|---|---|---|
| `airline` | str | pattern `^[A-Z0-9]{2}$` |
| `number` | int | 1–9999 |
| `in_data` | bool | true when this airline and number appear in the on-time data for the period (`flight_numbers`) |

### LookupMatch

One covered itinerary that a lookup found.

| Field | Type | Rules |
|---|---|---|
| `route_id` | `RouteId` | |
| `itinerary_id` | str | non-empty |
| `origin`, `hub`, `dest` | `Iata` | `route_id` is `origin-dest`; the hub differs from both |
| `airline`, `airline_out` | `Airline` | |
| `dep_local_min`, `arr_local_min` | `LocalMinute` | the usual times (`schedule`) |
| `layover_min` | `NonNegInt` | the usual layover |
| `result` | `Rate` | the full-period result, identical to the document's `result` |
| `legs` | list[`MatchedLeg`] | the inbound, then the outbound, flight with the number matched and its share of the period's days. For a one-number lookup, only the leg that carried the number |
| `connected_on_date` | bool \| None | set only for a date in the period: whether the itinerary connected that day (its paired days) |
| `numbers_on_date` | bool \| None | set only for a date in the period: whether its flights carried the asked numbers that day (the outbound on its own day, `out_day_offset` later) |
| `month` | `MonthRate` \| None | set only for a date outside the period: the same calendar month's result in the period (`note_ids` empty) |

### MatchedLeg

| Field | Type | Rules |
|---|---|---|
| `role` | `"inbound"` \| `"outbound"` | |
| `flight_number` | str | for example `DL988` |
| `share_of_days` | `Share` | > 0: the days the slot carried this number ÷ the slot's scheduled days |

### Lookup

| Field | Type | Rules |
|---|---|---|
| `data_version` | `DataVersion` | |
| `period` | `DataPeriod` | |
| `flights` | list[`FlightRef`] | 1 or 2, as asked |
| `date` | date \| None | as asked |
| `date_in_period` | bool \| None | null exactly when `date` is null |
| `history_month` | str \| None | `YYYY-MM` in the period. Set exactly when `date_in_period` is false |
| `outcome` | `LookupOutcome` | see below |
| `swapped` | bool | true only when the matches use the flights in reversed order |
| `matches` | list[`LookupMatch`] | ordered by full-period feasibility (rate descending, then paired days descending, then `itinerary_id`), insufficient data last. At most 50 |
| `total_matches` | `NonNegInt` | ≥ `len(matches)` |
| `using_either` | list[`LookupMatch`] | only for `no_covered_connection`: the itineraries using either flight, ordered as `matches`, at most 50 |

`LookupOutcome` is one of:
- `found`: at least one match;
- `number_not_in_data`: at least one flight has `in_data` false, and there are no matches;
- `no_covered_connection`: every number is in the data, but no covered itinerary uses them together (or, for one number, none uses it);
- `not_on_date`: with a date in the period, the numbers form a covered itinerary, but not on that day. `matches` then holds those itineraries, each with `connected_on_date` false, so the page can show the full-period result labelled (FR-009).

Validators:
- `matches` is empty exactly when the outcome is `number_not_in_data` or `no_covered_connection`.
- `using_either` is non-empty only for `no_covered_connection`.
- `connected_on_date` and `numbers_on_date` are set on every match exactly when `date_in_period` is true.
- `month` is set on every match exactly when `date_in_period` is false.
- A `MonthRate` with paired days below the minimum has the status `insufficient_data` and no rate.

`ApiError` gains no new kinds: unreadable query parameters are `bad_request`.

## Database tables (schema 1.1.0)

These are added by `serve-search` (research R2). The feature 006 tables are unchanged.

### flight_numbers

| Column | Type | Notes |
|---|---|---|
| `airline` | VARCHAR | marketing airline |
| `number` | INTEGER | |

Every number in `slots_days`: 34,430 rows.

### flight_slots

| Column | Type | Notes |
|---|---|---|
| `airline`, `number` | VARCHAR, INTEGER | sorted by these |
| `slot_id` | VARCHAR | only slots used by a covered itinerary |
| `days` | INTEGER | the days the slot flew under this number |
| `share` | DOUBLE | `days / slots.scheduled_days`, in (0, 1] |
| `day_mask` | BLOB | 46 bytes. Bit `i` set when it flew that number on period day `i` |

### search_itineraries

| Column | Type | Notes |
|---|---|---|
| `itinerary_id` | VARCHAR PK | |
| `route_id`, `origin`, `hub`, `dest` | VARCHAR | |
| `slot_in`, `slot_out` | VARCHAR | ART-indexed |
| `airline`, `airline_out` | VARCHAR | |
| `dep_local_min`, `arr_local_min`, `layover_min` | INTEGER | from the document's `schedule` |
| `out_day_offset` | INTEGER | days from the inbound flight's service date to the outbound's: 0, 1 overnight, or -1 from Guam across the date line (feature 011), from the usual schedule (review round 1) |
| `status` | VARCHAR | the document's `result` |
| `rate` | DOUBLE | NULL for insufficient data |
| `paired_days`, `count_feasible` | INTEGER | the document's `result` |
| `month_keys` | VARCHAR[] | `YYYY-MM`, in the document's order |
| `month_status` | VARCHAR[] | |
| `month_paired` | INTEGER[] | |
| `month_rate` | DOUBLE[] | the month's rate, NULL unless its status is `ok` |
| `paired_mask` | BLOB | 46 bytes, from `daily.day_offset` |

Every value is copied from the itinerary's route document, so the lookup and the explorer cannot disagree. A test compares every row against its document on the fixture database, and the validator compares a sample of rows on the full database.

### Validation additions (`validate_database`)

The validator also checks that:
- every itinerary in a document has exactly one `search_itineraries` row with equal values;
- every `flight_slots` slot is the `slot_in` or `slot_out` of some itinerary;
- each `day_mask` has `days` bits set, all within the period;
- every `paired_mask` has `result.paired_days` bits set;
- every `(airline, number)` in `flight_slots` is in `flight_numbers`.

`content_digest` covers the three tables in key order.

## Web-side types (not in the contract)

| Type | Fields | Notes |
|---|---|---|
| `TripQuery` | `flights: {airline, number}[]`, `date: string \| null`, `extra: string[]`, `problems: string[]` | the output of `parseTrip(text)` and of `parseCheckLink(search)` |
| `BrowseFilters` | `airlines: string[]`, `hubs: string[]`, `timeOfDay: ("morning" \| "afternoon" \| "evening")[]`, `minRate: number \| null`, `date: string \| null` | |
| `BrowseRow` | `itinerary`, `hidden` reason | built by `browseRows(route, filters)` from a validated `RouteFile` |
| `SearchLoad` | `ready`, `waking`, `unavailable`, `version_mismatch`, `examples_only` | as `RouteLoad` in feature 006 |

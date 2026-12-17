# Data Model: Trips with Two Stops

The contract models are in `pipeline/src/flight_pipeline/api_models.py`. The generated types and schema are in `shared/`.

## Derived table `sold_two_stop.parquet` (`SoldTwoStop`)

One row per sold routing: `origin`, `stop1`, `stop2`, `dest`, `airline1`, `airline2`, `airline3`, `passengers` (sampled, summed over the period; at least 10). `serve-search` writes it from the ticket files when it is missing. `prepare` deletes it, so new ticket files are always read.

## Database tables (schema 1.3.0)

| Table | Columns |
|---|---|
| `two_stop_trips` | `itinerary_id` (key), `route_id`, `slot1` to `slot3`, `offset2` and `offset3` (days after the first flight's date on which the second and third usually leave), `rate`, `paired_days`, `paired_mask`, `excluded_mask` (connecting days left out because actual times are missing) and `open_mask` (days whose trip is partly outside the period), each with one bit per day of the period, `document` (`TwoStopTrip` as JSON) |
| `two_stop_slots` | `airline`, `number`, `slot_id`, `share` (of the slot's days with this number), `day_mask` |

Airports that only these trips serve are added to `airports`. The rules are in the metadata as `meta.two_stop` (`TwoStopParameters`).

## `TwoStopParameters`

`min_sold_passengers` (10), `recurrence_threshold` (0.6), `min_sample_days` (30), `month_min_days` (20), `boarding_cutoff_min` (15). Only the first is new; the others are the one-stop rules.

## `TwoStopTrip`

| Field | Rule |
|---|---|
| `itinerary_id` | `LIT-ATL-SEA-ANC:DL0800+DL1100+DL1430`: four airports, then each flight's airline and slot time |
| `route_id` | Origin and final airport |
| `legs` | Exactly 3 `TwoStopLeg`s: airports, airline, usual `flight_number`, `share_of_days`, usual local times. Each leaves from where the one before arrives; the four airports differ |
| `connections` | Exactly 2 `TwoStopConnection`s: `airport`, `layover_min`, `min_connection_min`, `count_feasible` and `rate` (this connection alone), `failed_here` (days that failed here first) |
| `travel_min` | First departure to last arrival in the usual schedule |
| `arr_day_offset` | Days from the local date of departure to that of arrival |
| `sold_passengers` | From the routing |
| `status`, `rate` | `ok` with a rate from 30 paired days, otherwise `insufficient_data` without one. The connections' rates follow the same rule |
| `paired_days`, `count_worked` | `count_worked` + both `failed_here` = `paired_days` |
| `cancelled_days`, `diverted_days` | Paired days with a cancelled, or else a diverted, flight. They are part of the failed days |
| `excluded_quality` | Days left out because a flight's recorded times are missing or inconsistent |
| `months` | One `TwoStopMonth` per month of the period; they add up to the trip. A rate from 20 days |

Order in every list (`two_stop_order_key`): rate, highest first; then more paired days; then id. Without a rate: last.

## `TwoStopRoute`

A pair's trips: `route_id`, `definition`, `parameters`, `trips` (at most 50), `total`.

## `TwoStopLookup`

| Field | Rule |
|---|---|
| `flights`, `records` | The three asked flights, and each one's own record (feature 008), in the asked order |
| `date`, `date_in_period`, `history_month` | As for `Lookup` (feature 007) |
| `outcome` | `found`, `not_on_date`, `no_covered_trip`, `number_not_in_data` |
| `travel_order` | The numbers in the order flown, only when it is not the asked order |
| `matches` | At most 50 `TwoStopMatch`es, with `total_matches`: `trip`, `number_shares` (in travel order), `on_date` ([states](contracts/api.md)), `numbers_on_date` (both only for a date in the period) |

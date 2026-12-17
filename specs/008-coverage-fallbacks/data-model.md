# Data Model: Coverage Fallbacks

**Feature**: [spec.md](spec.md) · **Research**: [research.md](research.md)

These models are Pydantic, in `pipeline/src/flight_pipeline/api_models.py`; the TypeScript types are generated from them. Feature 007's models are extended, not replaced.

## SmallSample

| Field | Type | Rules |
|---|---|---|
| `observed_days` | int | floor ≤ n < `min_sample_days` |
| `count` | int | 0 ≤ count ≤ observed_days: days that worked (itineraries) or arrived on time (records) |
| `low_tenths` | int | 0–10, ≤ `high_tenths`. Wilson 95% low end, floored to tenths |
| `high_tenths` | int | 0–10. Wilson 95% high end, ceiled to tenths |

## FlightRecord

One flight number on one leg over the period.

| Field | Type | Rules |
|---|---|---|
| `flight_number` | str | for example `DL988` |
| `origin`, `dest` | Iata | differ |
| `dep_local_min`, `arr_local_min` | LocalMinute | the most frequent scheduled pair, local (review round 4) |
| `scheduled_days` | int ≥ 1 | |
| `on_time` | int | ≤ `scheduled_days − excluded − cancelled − diverted` |
| `cancelled`, `diverted`, `excluded` | int ≥ 0 | sum with `on_time` ≤ `scheduled_days` |
| `status` | `ok` \| `insufficient_data` | `ok` exactly when `scheduled_days − excluded` ≥ min sample |
| `on_time_rate` | Share \| None | set exactly when `ok`; equals `on_time / (scheduled_days − excluded)` |
| `small_sample` | SmallSample \| None | set exactly when insufficient and the sample ≥ floor |

## FlightRecords

| Field | Type | Rules |
|---|---|---|
| `flight` | FlightRef | from feature 007 |
| `legs` | list[FlightRecord] | at most 10, ordered by usual departure. The compared legs, then the legs of the listed itineraries, are kept before any others (review round 5). Empty exactly when `flight.in_data` is false |
| `total_legs` | int | ≥ len(legs) |

## HubPool

| Field | Type | Rules |
|---|---|---|
| `hub` | Iata | |
| `band` | `lt45` \| `45_59` \| `60_89` \| `90_119` \| `ge120` | |
| `time_of_day` | `morning` \| `afternoon` \| `evening` | the inbound flight's arrival at the hub |
| `itineraries`, `paired_days`, `count_feasible` | int | feasible ≤ paired |
| `status` | `ok` \| `too_few` | `ok` exactly when itineraries ≥ 3 and paired ≥ 30 |
| `rate` | Share \| None | set exactly when `ok` |

## UncoveredPair

> Feature 011 renamed the reason `hub_not_analyzed` to `no_covered_connections_there` and removed `analyzed_hubs`: see [its contract](../011-more-data/contracts/api.md).

| Field | Type | Rules |
|---|---|---|
| `reason` | `no_meeting_airport` \| `hub_not_analyzed` \| `returns_to_origin` \| `airlines_not_paired` \| `leaves_before_arrival` \| `layover_outside_limits` \| `not_sold_or_rare` | |
| `first`, `second` | FlightRecord | each number's usual leg, in the order used |
| `hub` | Iata \| None | the meeting airport; null for `no_meeting_airport` |
| `analyzed_hubs` | list[Iata] | sorted |
| `layover_min` | int \| None | set unless `no_meeting_airport` or `leaves_before_arrival` |
| `leaves_early_min` | int \| None | 1–719, set exactly for `leaves_before_arrival`: how long before the first flight's arrival the second usually leaves |
| `min_connection_min`, `max_layover_min` | int | the analyzed limits |
| `hub_pool` | HubPool \| None | set exactly for `not_sold_or_rare` |

## Changes to feature 007 models

- `LookupMatch.small_sample: SmallSample | None` is set exactly when `result.status` is `insufficient_data` and `paired_days` ≥ floor.
- `Lookup` gains:
  - `records: list[FlightRecords]`, one per asked flight, in order;
  - `not_covered: UncoveredPair | None`, set only for `no_covered_connection` with two numbers;
  - `alternatives: list[LookupMatch]` (≤ 5, feasibility order) and `alternatives_total: int`, non-empty only with `not_covered`. An alternative's `connected_on_date` and `numbers_on_date` are always null: they are not the asked flights. Outside the period, its `month` history is set as for any match (review round 2).

## New responses

- **`SmallSamples`**: `data_version`, `route_id`, `parameters: SearchParameters`, and `items: dict[itinerary_id, SmallSample]` (only the itineraries that qualify).
- **`PairCoverage`**: `data_version`, `origin`, `dest`, `covered: bool`, `reverse_covered: bool`, `hubs_from_origin: list[Iata]`, `hubs_to_dest: list[Iata]`.
- **`SearchParameters`** (in `ServeMeta.search` and `SmallSamples.parameters`): `small_sample_floor` 5, `min_sample_days` 30, `on_time_minutes` 15, `pool_min_itineraries` 3, `pool_min_days` 30, `layover_bands`, `min_connection_min` 30, `min_connection_partner_min` 45, `min_connection_by_hub` (empty today), `max_layover_min` 240 and `partners` (AA with AS). The minimum sample, the connection limits and the partners come from the pipeline configuration.

## Database (schema 1.2.0)

| Table | Columns | Notes |
|---|---|---|
| `flight_records` | `airline`, `number`, `origin`, `dest`, `scheduled_days`, `on_time`, `cancelled`, `diverted`, `excluded`, `dep_local_min`, `arr_local_min` | sorted by airline and number |
| `hub_pools` | `hub`, `band`, `time_of_day`, `itineraries`, `paired_days`, `feasible` | from `search_itineraries` |
| `search_itineraries` | `+ hub_arr_local_min` | ART index on `route_id` |

The validator checks:
- every record against a recount of the flights;
- every pool against a recount over the rows;
- the counts' bounds.

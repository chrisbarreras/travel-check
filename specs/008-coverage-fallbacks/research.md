# Research: Coverage Fallbacks

**Feature**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

## R1. Flight records come from `flights.parquet`

**Decision**: `serve-search` adds a table `flight_records`: one row per (marketing airline, flight number, origin, destination) in the data. It has 222,038 rows on the full data. Columns:
- `scheduled_days`;
- `on_time`: not cancelled, not diverted, and arrived less than 15 minutes after the scheduled arrival in UTC (revised in review round 1);
- `cancelled`, `diverted`;
- `excluded`: no actual arrival time although neither cancelled nor diverted (0 on the full data, but handled);
- the usual scheduled local departure and arrival minutes: the most frequent pair, with ties to the earliest (revised in review rounds 1 and 4: a median breaks across midnight, and choosing each time alone can mix two schedules).

The share's denominator is `scheduled_days − excluded`.

**Rationale**: these are the BTS columns the pipeline already normalizes, so this needs no new source. One leg per row keeps a reused number's flights apart (D19).

**Alternatives**: BTS's own `ArrDel15` flag. It is not in the normalized table; the UTC difference is equivalent and already validated.

## R2. Hub pools from the search rows

**Decision**: a table `hub_pools(hub, band, time_of_day, itineraries, paired_days, feasible)`. It is aggregated from `search_itineraries` over the itineraries that have paired days, including thin ones. Their days count toward the pool, and every value comes from the itineraries' published results.
- **Band:** taken from `layover_min`, with bands under 45, 45–59, 60–89, 90–119 and 120 or more.
- **Time of day:** taken from the inbound flight's usual hub arrival, a new column `hub_arr_local_min` from each document's schedule.
- **A pool is shown** when it has at least 3 itineraries and 30 paired days.

**Rationale**: it is a pooled share of days. Its definition is "of all days similar covered connections at this hub were scheduled to connect, the share that worked". It is a new statistic with its own definition in the methodology (D20).

## R3. Small samples: the 95% Wilson interval in tenths

**Decision**: `small_sample(k, n)` returns the counts and the interval for `floor ≤ n < 30`, or nothing otherwise. The interval is the 95% Wilson score interval (z = 1.959964), with the low end floored and the high end ceiled to whole tenths. It is one Python function in the pipeline package, and the API calls it for each record or itinerary it returns. That is arithmetic on stored counts, like the transfer-time rate. Its cases are in `shared/test-cases/small-sample.json`. The browser only formats the result, so no browser implementation is needed (constitution II applies to calculations that run in both places).

**Examples**: 8 of 10 → (0.490, 0.943) → "roughly between 4 and 10 in 10 days". 6 of 7 → "between 4 and 10". 4 of 7 → "between 2 and 9".

## R4. Reasons and facts from usual legs

**Decision**: a number's usual leg is its `flight_records` row with the most scheduled days; ties go to the earliest departure. For two numbers A and B (after feature 007's lookup finds no covered itinerary in either order):
1. `A.dest ≠ B.origin` → `no_meeting_airport`, with both legs.
2. The meeting airport is not an analyzed hub (the hubs in `search_itineraries`) → `hub_not_analyzed`, with the hubs.
3. Layover = `(B.dep_local − A.arr_local) mod 1440`, both at the hub. Below the default minimum connection time (30) or above the maximum layover (240) → `layover_outside_limits`, with the layover and the limits.
4. Otherwise → `not_sold_or_rare`, with the hub pool for that band and time of day.

Revised in review round 2 (D26): the reason is chosen from every leg of both numbers, not only the usual legs. A pair of legs that meet is preferred in the asked order, then in reverse (and the page says the order was reversed). Then the reason closest to a connection wins, then the most combined days. The usual legs are used only when no legs meet in either order.

## R5. Alternatives and browse coverage facts

**Decision**:
- **Alternatives:** the `search_itineraries` rows with `route_id = A.origin-B.dest`, ordered as in feature 007, limited to 5, with the total. They are returned as `LookupMatch` with no date fields when no date was asked.
- **Browse:** a new endpoint, `GET /v1/coverage/{origin}-{dest}`, says whether the pair and its reverse are covered. It also lists the hubs of covered routes from the origin and to the destination, from the `routes` table's `hubs` column. It is precomputed at startup per origin and destination.

## R6. Contract and API shape

**Decision**:
- **`Lookup` gains:**
  - `records`, per asked flight, the legs (up to 10) with the total;
  - `not_covered`, a reason with its facts, or null;
  - `alternatives` with `alternatives_total`.
- **`LookupMatch` gains** `small_sample` (null unless insufficient and at least the floor).
- **New:**
  - `GET /v1/routes/{id}/small-samples`, so browse rows can show counts without changing route documents;
  - `GET /v1/coverage/{pair}`;
  - `meta.search` publishes the parameters (D24).
- **Schema 1.2.0.**

## R7. Performance

**Budget**:
- **Records:** an indexed lookup per number.
- **Hub pool:** one row.
- **Alternatives:** one indexed query on `route_id`, so an ART index on `search_itineraries.route_id` is added.

The local target stays a 95th percentile of 100 ms.

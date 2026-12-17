# Methodology

How the project turns public flight records into connection-feasibility numbers. The sections up to Known limitations describe the Phase 0 experiment (feature `001-bts-connection-experiment`); [Phase 1](#phase-1-showcase-data-feature-002-showcase-data-pipeline) describes what the showcase data changes and adds. The Phase 2 sections describe what the service adds; [the last one](#phase-2-newer-data-connections-at-any-airport-feature-011-more-data) gives **the periods of today's results**. Calibration and holdout testing are Phase 3.

Every number the project reports has a written definition, a sample size and a data period (constitution, Principle I). The definitions below are the ones the code implements; the tests that check them are named in brackets.

## Data sources

| Source | Used for | Period (Phase 0) |
|---|---|---|
| BTS **Marketing Carrier On-Time Performance** (monthly pre-zipped files) | every scheduled flight: marketing and operating airline, schedule, delays, cancellations, diversions, delay causes | July 2024 to June 2025 |
| BTS **Airline Origin and Destination Survey, DB1B Market** (quarterly pre-zipped files) | which one-connection and two-connection routings are actually sold, and by which airlines (a 10% ticket sample) | quarters 2024-3 to 2025-2 |
| BTS **T-100 Domestic Segment (U.S. Carriers)** | passengers boarded per airport, for the hub score only | July 2024 to June 2025 |
| `airportsdata` (MIT) | IANA time zone of each airport; since feature 004, also the name, city and coordinates of each showcase airport for the explorer map | pinned package version; one override (PBI) in configuration |
| `tzdata` (Apache 2.0) | time-zone rules | pinned package version; the pipeline never reads a system time-zone database, so the same rules apply on every operating system |

These are Phase 0's periods. The current results use newer ones, [given below](#phase-2-newer-data-connections-at-any-airport-feature-011-more-data). In Phase 0, all sources cover the same 12 months, in whole quarters (ADR-0013). DB1B is published about 15 months after a quarter ends, so it sets the period: July 2024 to June 2025 is the latest year for which all three sources exist.

All inputs are pinned: every monthly and quarterly file and the T-100 extract have a SHA-256 checksum in `config/phase0.toml`, and `acquire` stops when a file doesn't match. Runs from files already in place (`run --no-acquire`, `verify`) don't re-check the extracted CSVs; a changed file there shows up as changed output hashes. The T-100 data is downloaded through the TranStats form by script; if that fails, a manual download is accepted only if it matches the pinned checksum.

## From records to UTC instants

BTS gives local clock times without a time zone, and actual clock times without a date. So the pipeline never infers dates from clock times. Instead (research R3, ADR-0008):

- scheduled departure = flight date + scheduled departure time, in the origin airport's zone, converted to UTC;
- scheduled arrival = scheduled departure + scheduled elapsed minutes;
- actual departure = scheduled departure + departure delay minutes;
- actual arrival = actual departure + actual elapsed minutes.

These are exact across midnight, time zones and daylight-saving changes. A check compares the computed instants with the BTS clock times; more than 1% disagreement stops the run. Over the 12-month period, 0.0015% of flights (114) disagreed and were excluded. [`test_timeconv.py`, `test_normalize.py`]

## Data quality

Each record is flagged, and only `ok` records enter any sample:

- **duplicate**: an identical copy of another record (one copy is kept);
- **conflicting duplicate**: several records for one flight that disagree (all excluded);
- **missing actual times**: an operated flight without actual times;
- **clock-time mismatch**: computed instants disagree with BTS clock times by more than one minute.

Rows whose schedule can't be converted (missing or non-positive scheduled elapsed time, or an `HHMM` time with minutes of 60 or more) are dropped and counted as `invalid_schedule`; there were 2 in 7.7 million. Every count is reported by month in `reports/phase0/quality.json`. [`test_quality.py`]

## Hub selection

Hubs are chosen from the data, not by hand (FR-006 to FR-012):

1. **Candidates**: the 30 airports with the most scheduled departures.
2. **Metrics** per candidate: airline count (marketing airlines with at least 5% of departures), scheduled departures, passengers boarded, and the weather profile. A departure is *weather-affected* when it has weather-attributed delay minutes or was cancelled for weather; National Aviation System delays are excluded because they mix weather with congestion. The weather profile is the overall share and the share per season (unknown for a season with no weather-affected departures), and the season in which it peaks.
3. **Eligibility**: at least 15 qualifying itineraries from origins outside the candidate pool.
4. **Score**: airline count, departures and passengers, each scaled to 0–1 across the candidates, with equal weights. Ties are broken by airport code.
5. **Selection**: the 7 highest-scoring eligible candidates, adjusted by swapping in the next-best candidate where needed so that every major network (AA, DL, UA, WN, AS) has a hub, at least two hubs peak in winter and two in summer, and hubs lie above and below the pool's median weather share. Each selected hub's reason is reported; unmet constraints are named. [`test_hub_metrics.py`, `test_hub_selection.py`]

## Itineraries (ADR-0004, ADR-0013)

A *flight pattern* is a marketing airline, flight number, origin and destination. Its recurrence is the share of days in the period on which it was scheduled; cancelled flights count as scheduled.

An **itinerary** pairs an inbound pattern (origin → hub) with an outbound pattern (hub → destination). The rules run in this order (research R12), and the candidates each rule removes are counted for every selected origin/destination pair and shown in the report:

1. **Candidates.** Both patterns are sold by the same marketing airline, or by a listed partner pair (AA and AS); the operating airline is never used. Each pattern is scheduled on at least 60% of days. This is necessary for rule 4, so it removes nothing rule 4 would keep.
2. **Layover.** The median scheduled layover is at least the hub's minimum connection time (30 minutes; 45 for partner connections) and at most 4 hours. Pairing works on patterns, using median local times at the hub, so it never joins every daily flight with every other.
3. **Sold routing.** DB1B shows at least 30 sampled passengers over the period on the same origin, hub and destination, with the same selling airline on each leg as the two flights' marketing airlines. A DB1B row with two coupons is a trip with exactly one connection; rows are summed over the four quarters. Legs whose selling airline is not recorded (`--`) are not counted, and their share of passengers is reported. Selling airlines that are not marketing airlines in the on-time data (after the code map) are listed in the report with their passengers; their routings can never match an itinerary. A configured code map can translate DB1B airline codes to the on-time data's marketing codes; it is empty for Phase 0. This rule removes routings nobody buys, such as long detours through a hub in the wrong direction.
4. **Connection-level recurrence.** The two flights connect on at least 60% of days in the period: on each day the inbound flight is scheduled, an outbound flight is scheduled within the layover limits after the inbound's scheduled arrival (the same daily matching as the feasibility stage below, on schedules only; cancelled flights count as scheduled). Two flights can each run every day yet connect only on some days, when one of them changes its time; such itineraries are removed.

Each itinerary records its share of connecting days (`connect_share`) and its sampled DB1B passengers (`sold_passengers`). Its scheduled layover and travel time are the medians of the daily scheduled values (UTC) on the days the two flights connect, so they describe the itinerary as flown even when a flight changes schedule during the year. Rule 2 uses the two flights' separate median times as a cheap pre-filter; when the flights change schedule at different times it can exclude an itinerary that would connect. DB1B identifies the selling airline per leg, not the flight number, so all flight pairs on a sold routing that meet the other rules qualify. Hub eligibility uses the same rules. [`test_itineraries.py`, `test_db1b.py`]

## Connection feasibility (ADR-0005)

For each itinerary and each day its inbound flight was scheduled, the pipeline finds the outbound flight scheduled to leave within the layover limits after that day's inbound arrival, which can be on the next calendar day. Then:

- a day with no such outbound flight is excluded as *not connecting*;
- a day where either leg failed a quality check is excluded as *data quality*;
- otherwise the day is **cancelled** (either leg), else **diverted** (either leg), else **feasible** when the raw slack is at least the boarding cutoff (15 minutes) plus the minimum connection time, else **insufficient time**.

**Raw slack** is the outbound flight's actual gate departure minus the inbound flight's actual gate arrival, from UTC instants, for the same connection day. Per-leg delay distributions are never combined as if independent.

**Connection feasibility** of an itinerary is the share of paired days that were feasible. An itinerary qualifies when its scheduled layover reaches the minimum connection time, but a day is feasible only when the actual slack also covers the boarding cutoff. So an itinerary scheduled with less than minimum connection time plus boarding cutoff (for example 31 minutes against 30 + 15) is feasible only on days when the inbound flight arrives early or the outbound leaves late; the report flags these itineraries next to every showcase example. With fewer than 30 paired days the itinerary shows "insufficient data" and no rate. Each result also reports the failure counts, the excluded days by reason, and slack percentiles (p10, p50, p90, using the "lower" rule, so every value is an observed minute). [`test_daily_outcomes.py`, `test_itinerary_results.py`]

This measures **connection feasibility**, not what happened to travelers: the data has no passenger records.

## Origin/destination pairs and comparability

Two itineraries are **comparable** when they share an origin and destination, their scheduled travel times differ by at most 60 minutes, and their scheduled departures from the origin are within 3 hours of each other (local time of day). Price is out of scope, so similarity is defined by time.

The 15 analyzed origin/destination pairs are chosen from the data: pairs with at least two qualifying itineraries, ranked by their number of comparable pairs, with at least half having a regional (non-hub) origin and at most three per main hub. [`test_comparability.py`, `test_od_selection.py`]

## Sensitivity (FR-027, FR-028)

Every analyzed itinerary is re-evaluated under 27 scenarios: minimum connection time 20, 30 or 45 minutes; boarding cutoff 10, 15 or 20 minutes; recurrence threshold 50%, 60% or 75%. Hub and pair selection stay fixed. Each scenario moves every minimum connection time by the same amount, so partner connections use 35, 45 and 60 minutes (the default minimum plus the 15-minute partner premium), and any per-hub minimum moves the same way. Itineraries are rebuilt in each scenario with the same four rules. The minimum applies to which itineraries qualify (layover and connecting days), to which days connect, and to the feasibility threshold. On a day whose scheduled layover is below the scenario's minimum, the connection would not be sold, so that day is excluded as not connecting rather than counted as a failure. A stricter minimum therefore changes the set of paired days as well as the threshold, and an itinerary's rate can rise under a stricter minimum when its tightest days drop out. The recurrence threshold applies to the share of connecting days, so it decides which itineraries qualify but never changes a rate. Robustness is therefore reported as **settings compared**, with the settings a showcase was not compared at named next to it: the number of distinct (minimum connection time, boarding cutoff) settings, out of 9, at which both itineraries of a pair had sufficient data in some recurrence scenario (`settings_compared`). A comparable pair is **assumption-sensitive** when its order by connection feasibility reverses in any scenario. Scenarios where an itinerary doesn't qualify or has insufficient data are reported, not counted as reversals; each pair also records how many of the 26 other scenarios it was compared in (`scenarios_compared`, in `summary.json`). [`test_sensitivity.py`]

## Showcase examples and the go criterion (FR-029, FR-030)

A **showcase example** is a comparable pair, both itineraries with sufficient data, observed on at least 30 of the same dates (so they were real alternatives at the same time and the interval is genuinely paired), and not assumption-sensitive, whose connection feasibility differs by at least 10 percentage points, with a 95% confidence interval for the difference that excludes zero.

The interval comes from a **paired day-level bootstrap** (research R5): the service dates on which either itinerary has an outcome are resampled with replacement 10,000 times (fixed seed), each itinerary's rate is computed on the drawn dates where it has an outcome, and the interval is the 2.5th to 97.5th percentile of the differences. Resampling whole days keeps the correlation between itineraries flying on the same day, such as shared weather. [`test_bootstrap.py`, `test_showcase.py`]

The **go criterion** is met with at least 3 showcase examples spread across at least 2 hubs. An example counts toward the hubs of both its itineraries, so one comparison of an itinerary through ORD with one through ATL spans 2 hubs. The decision is recorded in [ADR-0012](adr/0012-phase0-go-no-go.md).

## Precision

Rates are reported in whole percent and differences and confidence limits in whole percentage points: with the sample sizes here (219 to 365 paired days per analyzed itinerary at the default assumptions, at least 183 in any scenario; the minimum is 30), one day changes a rate by about 0.3 to 0.5 points, and much more for itineraries near the minimum, so decimals would claim precision the data doesn't have. Airport-level weather shares, based on 50,000 or more departures each, are shown with one decimal. Full-precision values (6 decimals) stay in `summary.json` and the Parquet tables for auditing.

## Reproducibility

One command rebuilds everything from the pinned configuration, and `verify` reruns it, compares the SHA-256 of every output with the committed `reports/phase0/manifest.json`, and compares the committed report files byte for byte. Report files are always written with LF line endings so the hashes hold on every operating system. Determinism comes from explicit sort orders, a fixed random seed, rates computed from integer counts, floats rounded to 6 decimals and fixed Parquet writer settings (research R8). [`test_determinism.py`]

## Known limitations

- Airlines sometimes hold an outbound flight for connecting passengers; the data can't show this.
- Gate changes and walking distances between gates are not in the data.
- How full flights were is not considered; a feasible connection doesn't mean a seat was available.
- Transfer time is assumed (the hub's minimum connection time), not measured.
- Results are historical frequencies for the data period, not predictions.
- Many comparisons are made (541 comparable pairs, each at 95%) with no multiple-comparison correction, so an individual example can be a chance result; the go decision rests on the number and spread of examples, and showcase pairs often share an itinerary.
- Weather is measured only through weather-attributed delays and weather cancellations.
- Sold routings come from DB1B, a 10% ticket sample. A routing sold rarely can fall below the 30-passenger minimum and be left out. DB1B identifies the selling airline per leg but not the flight, so every flight pair on a sold routing that meets the other rules qualifies, even if most passengers on that routing use other flights. DB1B fares are not used.
- The analysis period (July 2024 to June 2025) is set by DB1B's publication lag, so it is older than the latest on-time data. (Since feature 011 each source has its own period.)
- Itineraries are identified by flight number, and each flight must be scheduled on most days. Airlines that reassign flight numbers often are therefore missing: Southwest has no itinerary, and American is underrepresented. The report lists itineraries per airline next to the sold passengers through the selected hubs. (Phase 1 identifies itineraries by schedule slot instead.)
- "Regional origin" for pair selection means any airport that is not a selected hub, so large airports such as LGA count as regional. (Phase 1 uses airports outside the candidate pool.)

## Phase 1: showcase data (feature `002-showcase-data-pipeline`)

Phase 1 reruns the analysis with `config/phase1.toml` (outputs in `data/derived/phase1/` and `reports/phase1/`) and publishes curated showcase data for the explorer in `site-data/showcase/`. Phase 0's results are frozen at the git tag `phase0-final`. The sections below say what changed and define every measure the published files use; each published definition links to its section here.

### Itineraries

Itineraries are identified by **schedule slots**, not flight numbers (ADR-0014, research R1). For each marketing airline, origin and destination, every flight-day is assigned to exactly one slot:

1. Scheduled local departure minutes are clustered: a new cluster starts wherever the gap to the previous minute exceeds 30 minutes; a cluster wider than 60 minutes is split at its largest gap.
2. A cluster with several flights on some day is split into ranked sub-slots; flights on other days go to the free sub-slot carrying their flight number, else the one with the nearest reference time.
3. Schedule changes are joined, not split: each sub-slot is cut into runs at gaps longer than 7 days, and a run joins the run that starts at most 7 days after it ends and carries the same flight number across the boundary. A change and a change back (a winter schedule) is therefore one slot with both changes recorded. Each join is a schedule change.

A slot's reference time is the lower median of its local departure minutes; its ID is `{airline}-{origin}-{dest}-{HHMM}`. An itinerary pairs an inbound slot with an outbound slot, with ID `{origin}-{hub}-{dest}:{airline}{HHMM}+{airline}{HHMM}`. An airline that gives the same flight a different number on different days (such as Southwest) now has itineraries. Departure minutes are clustered on the clock from 00:00 to 23:59, so a schedule that straddles midnight forms two slots (ADR-0014). Each slot must still be scheduled on most days, so an airline whose departure times vary by day of week or season has fewer: from November 2025 to October 2026, 5% of Southwest's slots meet the 60% recurrence threshold, against 25% of American's, 42% of United's and 47% of Delta's. Southwest has 1,452 itineraries, against 45,039, 65,732 and 78,605 for the others.

The rules run in this order (research R2), with the candidates each removes counted per origin/destination pair:

1. **Slot recurrence**: each slot is scheduled on at least 60% of days.
2. **Bound pre-filter**: a candidate is dropped only when no combination of the inbound slot's local arrival minutes and the outbound slot's local departure minutes over the year (every distinct value) can give a layover within the limits (with an hour's margin for daylight-saving changes). It can never exclude an itinerary that would connect.
3. **Sold routing**, as in Phase 0.
4. **Daily matching**: on each day the inbound flight is scheduled, the earliest outbound flight of the slot scheduled at least the minimum connection time after its arrival, within 4 hours. Days whose matching window runs past the end of the period are excluded as *end of period*, not counted as failures. The layover limits apply only here; Phase 0's median-layover rule is gone.
5. **Connection share**: the two flights connect on at least 60% of the days in the period, less end-of-period days (`connect_share`); a day the inbound flight is not scheduled counts as not connecting (ADR-0013).

Median layover and travel time are taken over connecting days from daily UTC schedules.

<a id="flight-times"></a>**Flight times on the timeline** (feature 004):
- **Hub arrival and inbound duration:** the inbound flight's scheduled arrival at the hub (hub local time) and its scheduled duration, each the median over the same connecting days.
- **Hub departure:** that arrival plus the median layover.
- **Outbound duration:** the travel time less the inbound flight and the layover.

So the three parts always add up to the published travel time, and the hub departure always matches the layover. The medians of separate parts would not add up. The clock times are separate medians, and the final arrival is the median over the outbound flight's days. So adding a duration to a clock time can differ from the next time shown by some minutes, more where a daylight-saving change or a schedule change falls in the period.

### Connection feasibility

Unchanged from Phase 0 (see [Connection feasibility (ADR-0005)](#connection-feasibility-adr-0005)), on the new itineraries. A **paired day** is a day on which both flights were scheduled as a connection and passed the quality checks; cancelled and diverted days count as paired days that were not feasible. **Slack** is the actual minutes from the inbound flight's arrival to the outbound flight's departure; a day is feasible when slack is at least the transfer time (the minimum connection time) plus the boarding cutoff. The published data keeps each paired day's slack and outcome, so the explorer can recompute the rate for any transfer time; `shared/test-cases/slack-feasibility.json` specifies that calculation, and both the pipeline and the explorer run it. With fewer than 30 paired days a rate is shown as **insufficient data**, with its counts only. An itinerary is **tight** when its median scheduled layover is below the minimum connection time plus the boarding cutoff, or when more than 10% of its connecting days were scheduled below it (`tight_day_share_max`): on those days the connection was feasible only if the inbound was early or the outbound late.

### Nonstop comparison

The typical scheduled nonstop time of an airport pair is the median scheduled elapsed time of all its nonstop flights in the period, any airline. Each itinerary reports its travel time divided by that, rounded to 0.1 (for example "1.8 times the nonstop time"); without a nonstop in the period, no ratio is given.

### Sold routings

As in Phase 0: sampled DB1B passengers on the same origin, hub, destination and selling airlines, summed over the ticket sample's own quarters. Several itineraries can share one routing; each reports the routing's passengers and how many itineraries share it.

### Comparisons

As in Phase 0: two itineraries of a route are compared with a paired day-level bootstrap (10,000 resamples, 95%) over the days either was flown, and a showcase comparison differs by at least 10 points with an interval that excludes zero, on at least 30 shared days. Published comparisons list the higher itinerary first, with the difference and interval in points.

### Sensitivity

As in Phase 0: each comparison reports at how many of the 9 (minimum connection time, boarding cutoff) settings it was compared, and names the settings it was not.

### Curation

The showcase is selected by a deterministic rule (research R4):

1. Candidate routes have at least two itineraries and a showcase comparison. They are ranked by their strongest cross-hub showcase difference (routes with same-hub comparisons only come last), then by their number of comparisons, then by code.
2. Routes are taken in rank order up to 12, keeping at least half with a **regional origin**: an airport outside the 30-airport candidate pool (Phase 0 counted any non-hub, so large airports such as LGA counted as regional). Fewer than 8 routes is reported as a shortfall.
3. Balance applies to the comparisons kept: each route starts with its strongest comparison, and further comparisons are added, strongest first, while no route supplies more than a third of them, no airline or hub more than half (a comparison counts for both itineraries' airlines and hubs), at least half are cross-hub, and no route has more than 12 compared itineraries. If a cap still fails, comparisons are added or removed (one or two at a time, each route keeping at least one) while that lowers the total excess over the caps, and then added again within the caps; a cap that cannot be met is reported as a shortfall. The shares are published in `index.json` (`balance`) and the report.
4. The **landing example** is the strongest remaining cross-hub comparison whose lower itinerary is not tight and which was compared at every setting.

### Published data

`site-data/showcase/` holds `index.json` (coverage, routes, landing example, assumptions, definitions, attribution), `landing.json` (the landing comparison and its two itineraries, loadable alone) and one file per route under `routes/`. The shapes are Pydantic models (ADR-0007); `shared/schemas/showcase.schema.json` and `shared/types/showcase.ts` are generated from them and committed, and CI fails when they are stale. Every file is validated when written, written as sorted, compact, LF-terminated JSON with floats at 6 decimals, scanned for predictive or passenger-outcome wording, and kept within 2 MB gzip in all and 150 KB for `index.json` plus `landing.json`. `coverage` states the routes, hubs, airlines and period included, and what is not covered: international legs, two or more stops, separate tickets, airlines that do not report on-time data, flights outside the period, and anything not in the curated showcase. A route file holds every compared itinerary, then the route's others by sold passengers, up to 12; faster alternatives and connecting options may name itineraries of the route that are not in the file, and their entries carry every figure shown. `manifest.json` records sources, the configuration and disruption-notes checksums, package versions, the code version and git commit, every published file's checksum and the run time; `verify` reruns every stage and compares every published file byte for byte.

### Failure types

The paired days that were not feasible, by reason: too little time between operated flights, a cancelled leg, or a diverted leg; the **dominant** type is the largest (ties in that order).

### Monthly view

Connection feasibility within each calendar month of the period, by the inbound flight's date. A month needs at least 20 paired days for a rate; with fewer it shows **insufficient data**, and **no flights** when the itinerary was not scheduled that month. Twenty days keeps one day at 5 points or less. **Disruption notes** come from a curated list (`config/disruption_notes.toml`), each with dates, airlines or airports, a one-line description and a public source; a note is shown beside a month when its dates overlap the month and it names one of the itinerary's airlines or airports. Notes are labels only and never enter any calculation.

### Buffer

On each operated paired day (cancelled and diverted days excluded, since no layover helps them), the scheduled layover that would just have left enough time is the transfer time plus the boarding cutoff plus that day's scheduled layover minus its actual slack; that is, the day's delays are kept. The buffer is the smallest of those values that covers at least 95% of operated days (the value at position ceil(0.95 × n) in ascending order), rounded up to 5 minutes, shown next to the itinerary's median scheduled layover and the share of operated days on which its scheduled layover was at least that long (a median can hide a layover that varies by day): "a layover of 75 minutes would have been enough on 95% of operated days; this itinerary was scheduled with at least 75 minutes on 62% of them".

### Faster alternatives

For each itinerary, the other itineraries of the same route that leave within 3 hours and are at least 15 minutes shorter (the 60-minute travel-time tolerance of comparisons is lifted here), both with sufficient data on at least 30 shared days, whose paired 95% interval for the difference in feasibility (other minus this) has a lower bound no lower than −2 points. This is a non-inferiority test: a listed alternative was shown to be no more than 2 points worse, not merely "not significantly worse". Each reports the minutes saved, both rates, the interval and the shared days, sorted by minutes saved. An empty list means none met the rule.

### Connecting options

For each itinerary, the other qualifying itineraries with the same inbound flight and destination (other outbound flights at the hub), ranked by rate with their samples. One is flagged **better** only when the paired interval for its difference excludes zero.

### Schedule changes

A schedule change is a date from which a leg's scheduled local departure time differs from its most frequent value since the previous change by at least 10 minutes and stays at the new value for at least 7 consecutive scheduled days, plus every slot join (whatever its length). Each is reported with date, leg and old and new times, together with the itinerary's connection share.

### Find this itinerary

Per itinerary: origin, destination, marketing airlines, and for each leg the flight number used on most days with its share of days. The pipeline builds no URLs and fetches no fares or availability; the explorer builds search links from these fields.

## Phase 2: every built itinerary (feature `006-risk-api`)

The showcase covers 12 curated routes. The API covers every itinerary the pipeline builds under the Phase 1 rules: 195,364 itineraries on 28,404 origin/destination pairs, from 322 origins through 95 connecting airports, November 2025 to October 2026.

- **The same method.** The `serve` stage runs the Phase 1 method unchanged on every pair, at the published assumptions: the daily matching, connection feasibility, failure types, monthly view, buffer, faster alternatives, connecting options and schedule warnings. It works in batches of origin airports, to bound memory. For every itinerary that a showcase file publishes, the stage checks that its values are identical, and it fails otherwise.
- **Precomputed.** Every value is computed by the pipeline, including hundreds of thousands of paired bootstrap intervals (10,000 resamples each, fixed seed, so they reproduce exactly). The API looks routes up; it computes no statistic except the rate at a requested transfer time. Since feature 008 it also derives presentation values from stored counts with the pipeline's own functions ([ADR-0018](adr/0018-presentation-values-in-the-api.md)): shares, small-sample ranges and the reasons below.
- **Transfer time on request.** `GET /v1/routes/{route}/itineraries/{itinerary}/rate?transfer=N` counts the itinerary's paired days whose slack is at least N plus the boarding cutoff, by the rule in `shared/test-cases/slack-feasibility.json`. The pipeline, the API and the browser all pass those cases. `shared/test-cases/transfer-expectations.json` holds the API's answers for every itinerary of 24 routes (the 12 example routes of the fixed test data and 12 synthetic ones from the API's test fixture) at 5 transfer times (15, 30, 45, 60 and 90 minutes), and the browser reproduces every one.
- **Minimum sample.** As everywhere, an itinerary with fewer than 30 paired days shows "insufficient data" with its counts, and no rate, rank or comparison.
- **One build.** Each API response carries the data version: the code version, the commit the data was built from, and the checksums of the configuration and the disruption notes. The explorer uses API data only when it equals the version of the static files, so definitions and assumptions never mix across builds.
- **Coverage.** A route is covered when at least one itinerary was built for it. Routes are directional: LIT–LGA and LGA–LIT are separate, and the API says when only the other direction is covered. Airports missing from airportsdata are configured with their source (`[airports] overrides`, currently PBI).

## Phase 2: finding an itinerary (feature `007-route-search`)

Search adds no statistic. Every rate it shows is the itinerary's own full-period or monthly result, as computed above, with its sample and period.

- **Flight numbers.** The on-time data records each flight under the airline that markets it and that airline's number, including regional flights sold under a mainline code. Numbers that other airlines sell on the same flight (codeshares) are not recorded. A number that is not in the data for the period is reported as such, with the usual reasons, and no result is shown.
- **Matching numbers to itineraries.** An itinerary is a pair of recurring schedule slots (ADR-0014), and the flight number on a slot can change during the year. The search index records, for each number and slot, the days the slot flew under that number. Two numbers match an itinerary when its inbound slot carried the first and its outbound slot the second. Each match states the share of the slot's scheduled days that carried the number. Without a date, a number matches on any day of the period. When nothing matches in the order given, the reversed order is tried, and the result says so. With a date, the order in which the numbers flew a covered itinerary that day is used. One number can also fly an itinerary's first flight in one season and its second in another: with a date, the flight it flew that day counts; without one, the flight it flew on the larger share of days.
- **Dates.** A date is the departure date of the first flight. Inside the period, each itinerary's outbound flight is taken on its own day: the inbound date plus the itinerary's usual outbound day offset, derived from its schedule: 0, 1 for an overnight connection, or −1 from Guam, where the next flight leaves Honolulu on the date before. A known limit: 6 of the 195,364 itineraries begin with a San Francisco flight that left at 23:59 on 17 days and after midnight on the others, so their second flight's date is not always the same number of days later. A search for that second flight alone can be a day off about these 6 on 15 dates in April and May 2026. Their rates and a search for both flights are not affected. The page says, separately, what is known about the itinerary that day and whether its flights carried the asked numbers that day; itineraries that carried them are preferred. What is known is one of four things:
  - the flights were scheduled to connect, and the day is counted;
  - they were scheduled to connect, but the day is not counted, because a flight's recorded times are missing or inconsistent (see Data quality);
  - part of the trip is outside the data period, so the day is not known;
  - they were not scheduled to connect: at least one was not scheduled that day, or the time between them was under the minimum connection time or over 4 hours.

  How a single day went is not shown here. When no itinerary was scheduled to connect, the full-period result is shown, labelled. This speaks of covered itineraries only: a number can fly several legs in a day, so the page adds that it does not know whether the flights connected in another way. Outside the period, the page shows the result for the same calendar month of the period, labelled as history for that month, never as a forecast. A month below the minimum sample shows "insufficient data" with its count.
- **Browse order.** Itineraries on a pair are listed by full-period rate, highest first, then by more paired days; insufficient data last. A minimum-rate filter excludes itineraries with insufficient data and says how many it hides. Time of day is the scheduled local departure: morning before 12:00, afternoon 12:00–17:59, evening 18:00 or later.
- **Checked.** Every row of the search index is compared with its route document. A lookup of each itinerary's most common numbers finds that itinerary, checked over all 195,364 (`api/scripts/lookup_coverage.py`).

## Phase 2: when an itinerary is not covered (feature `008-coverage-fallbacks`)

When a search finds no covered itinerary, the page says why and shows what the data does hold. Each figure is labelled for what it is. None is ever shown as the connection's own rate.

- **A flight's own record.** For one flight number on one leg (airline, number, origin, destination), over the period:
  - **Days counted:** scheduled days, less days with no reported arrival time although the flight was neither cancelled nor diverted.
  - **On time:** flights that arrived less than 15 minutes after the scheduled arrival. This is the U.S. DOT standard: arriving 15 minutes late is late (BTS `ArrDel15`). A cancelled or diverted flight is not on time.
  - **Rate:** the share on time, from 30 counted days. A number reused through the day is several legs, each with its own record.
- **Why two flights are not covered.** A flight number usually flies several legs (7.2 on average), so the reason is chosen from every leg of both numbers, each at its usual times (the departure and arrival it was scheduled at together most often):
  - legs that meet are preferred, in the asked order first and then reversed (the page says when the order was reversed);
  - among those, the reason closest to a connection wins, then the most combined days;
  - when no legs meet in either order, the legs each number flew on the most days are compared.

  The reasons follow the itinerary builder's own rules (the minimum connection time is the hub's own when the configuration sets one):
  1. they do not meet at an airport;
  2. the second flight returns to the first one's origin: a round trip, not a one-stop itinerary;
  3. they meet at an airport where no one-stop itinerary connects that is covered: none is both sold often enough and flown on enough days;
  4. they are sold by different airlines that are not a listed partner pair, which the builder never connects;
  5. the second flight usually leaves before the first arrives. Clock times wrap at midnight, so a gap of more than 12 hours is read as leaving that much earlier when the second flight leaves earlier by the clock, or the first lands after midnight (its arrival clock time is more than 12 hours before its departure). Overnight flights from Hawaii step back less, so they are described as a long wait instead; both statements are true;
  6. the usual layover is outside the analyzed limits: the minimum connection time (30 minutes, or 45 for partner airlines) to 4 hours;
  7. otherwise, the one-stop trip is not sold as one ticket often enough in the DB1B sample, or the flights did not connect on enough days.

  These reasons are about one-stop trips. The same two flights can still be part of a covered trip with two stops, which a lookup of all three flights finds.
- **Similar connections at a hub.** A pooled share of days over every covered itinerary at the same hub, in the same layover band (under 45 minutes, 45–59, 60–89, 90–119, 2 hours or more) and with the inbound arrival in the same part of the day (morning before 12:00, afternoon, evening from 18:00). It is all their feasible days divided by all their paired days, and needs at least 3 itineraries and 30 paired days. Each itinerary's paired day is one scheduled connection, so the page gives the sample as scheduled connections, not days. It describes similar connections, not the flights asked about, and is never ranked against itineraries.
- **Covered alternatives:** the covered itineraries between the first flight's origin and the second flight's destination, the most reliable first.
- **Small samples.** From 5 observed days up to the 30-day minimum, the page gives counts, not a rate. For example: "worked on 8 of the 10 days we saw — too few days for a rate; roughly between 4 and 10 in 10 days".
  - The range is the 95% Wilson score interval, with the low end rounded down and the high end rounded up to whole tenths (`shared/test-cases/small-sample.json`).
  - It is never a percentage, never ranked, and never used in a filter or comparison (constitution I).
  - Below 5 days, only "insufficient data" and the count are shown, with no outcome: not even cancellations.
- **Parameters.** The floor, the on-time threshold and the pooled minimums are set in the configuration (`[search]` in `config/phase1.toml`), the bands in `pipeline/src/flight_pipeline/fallbacks.py`. They are published with the data in the database's metadata (decision D24).

## Phase 2: trips with two stops (feature `010-multi-stop`)

A two-stop trip is three recurring flights through two connecting airports. Each of its two connections follows the one-stop rules above. The result is for the whole trip.

- **Which trips are covered.** All of these must hold:
  - The routing is sold: at least 10 sampled passengers in DB1B over the ticket sample's own quarters, on directional trips with exactly three flights (one way of a ticket), with the same selling airlines. That is about 100 real passengers. The minimum is lower than the 30 for one stop because two-stop passengers are spread over many more routings: 30 would cover 3.6% of them, 10 covers 17%. It shows only that the routing is really sold; how reliable a result is depends on its days.
  - Each connection is within the one-stop limits: the same airline or a listed partner pair, the minimum connection time, and a layover of at most 4 hours.
  - All three flights connect on at least 60% of the period's days.

  The connecting airports can be any airports.
- **"The whole trip worked".** On a given day, both connections worked by the one-stop rule, from the actual times of that day's three flights: none was cancelled or diverted, and each stop had the minimum connection time plus the 15-minute boarding cutoff. The rate is the share of those days among the days on which all three flights were scheduled to connect.
- **Rates are never multiplied.** The two connections share the middle flight and often the same weather, so their failures are not independent. The trip is counted day by day.
- **Which connection failed.** Each failed day is counted once: at the first connection if it failed, otherwise at the second. The worked days and the two counts add up to the paired days. A cancelled middle flight breaks both connections and is counted at the first.
- **Each connection alone.** Its own share of the same days. It is never below the trip's rate, and the two must not be combined.
- **Minimums.** No rate below 30 paired days for a trip or a connection, or below 20 for a month. Days on which a flight's recorded times are missing or inconsistent are left out, and their number is shown.
- **A date in the period.** The page says whether the three flights were scheduled to connect that day. When a flight's recorded times are missing or inconsistent, or part of the trip is outside the data period, it says so instead of calling the flights unconnected. A month without a counted day says "no days counted".
- **Separate lists.** One-stop and two-stop results are never ranked or compared with each other. Two-stop trips are listed by rate, highest first, then by more paired days.
- **Parameters.** They are published in the database's metadata as `two_stop` (decisions D24 and D37).
- **Checked.** The counts of a sample of at least 200 trips are recounted from the flight data by separate code. For every trip, the sums and the limits above are checked. [`test_two_stop.py`]

## Phase 2: offline use and shared text (feature `009-installable-app`)

**Offline figures.** Without a connection, the site shows the 12 example routes from a copy saved on the device. The copy holds the published files themselves, each checked by its checksum when it is saved. So every figure has the same definition, sample and period as online. The copy is of the last version the device saved, which can be older than the live site; the footer shows the date its data was built. An example route shows at most 12 of its itineraries offline: the others need the data service.

**Pasted and shared text.** Text pasted into the box, or shared to the installed app, is read on the device. Only the flight numbers and the date are sent to the data service. The page's address holds only those too. Shared text is deleted from the device when the page has read it. The site cannot do this before its first visit on a device. So a share is sent to the site's host, which refuses it, in two cases: the app was installed from a store and never opened, or the browser's storage was cleared while the app stayed installed. Opening the app once prevents both. If the site has moved to a new address, text shared to an app installed from the old one is deleted unread.

## Phase 2: newer data, connections at any airport (feature `011-more-data`)

Each source has its own period, because each does different work ([ADR-0020](adr/0020-each-source-its-own-period.md)):

| Source | Period | What it decides |
|---|---|---|
| On-time records | November 2025 to October 2026 | every result: rates, records, months and failures |
| DB1B ticket sample | quarters 2024-3 to 2025-2 | only which routings are sold often enough to be included |
| T-100 passengers | September 2025 to August 2026 | only the score of the main hubs, which the project's report describes |

- **What the older ticket sample means.** It is published about 15 months after a quarter ends. A routing that has been sold only since July 2025 is missing until the sample catches up. A routing that airlines no longer sell as one ticket stays covered if its flights still connect on 60% of days. No rate is ever computed from the sample.
- **Connections at any airport.** One-stop trips are built through every airport that has a routing with at least 30 sampled passengers. All other rules are unchanged: the 60% rule, the layover limits, the partner pairs and the 30-day minimum. The examples are chosen from the same trips, through every such airport, and the sensitivity checks run on them too. The hub score still names 7 main hubs, but only to describe them in the project's report: it decides no trip, no example and no rate.
- **What that covers.** 195,364 one-stop trips on 28,404 pairs of airports (146,444 on 24,297 before this feature), and 7,729 two-stop trips on 2,004 pairs (10,289 on 2,388 before). Of the flights scheduled on 14 October 2026, 66% are known on 30 days or more; with the old period it was 34%.
- **When an airline rebuilds its schedule**, trips that existed for only part of the year are not covered, because their flights connect on less than 60% of the period's days. American did this in January 2026 at Dallas/Fort Worth and Charlotte, and at Charlotte again in August and October: in those months a third or more of its departures moved to another time of day, against about a tenth in a usual month. Its trips through Dallas/Fort Worth fell from 43,760 to 26,576. Two-stop trips, which need three stable flights, fell for the same reason. The rule is kept: a trip that no longer exists is not worth finding, and a new one has too few days.
- **An airline that stops flying** (Spirit, on 2 May 2026) has no covered trips, because its flights ran on less than 60% of the period's days. Its flights still have their own records.
- **Days at the edges.** A day whose connection reaches past either end of the data is left out, not counted as a failure. Before this feature only the last days were treated so. Across the date line, from Guam, it also happens on the first day.
- **Known disruptions.** Days with unusually many cancellations were listed from the data, and each event was then confirmed from an official source (`config/disruption_notes.toml`). The notes stand beside the values and change none.

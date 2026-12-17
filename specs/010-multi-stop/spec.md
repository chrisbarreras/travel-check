# Feature Specification: Trips with Two Stops

**Feature Branch**: `010-multi-stop`

**Created**: 2026-12-16

**Status**: Draft

**Input**: Phase 2 feature `multi-stop` from docs/roadmap.md and decision D1: "The same method extended: an itinerary works on a day only when every connection works that day; sold routings come from DB1B markets with three or more coupons; each connection must recur, and the layover limits apply to each. Bounded to sold routings to keep the number of candidates manageable; results report each connection's contribution to failures."

The owner asked on 2026-12-15 for Phase 2 to run unattended. Recommended decisions are adopted and logged in [specs/phase2-decisions.md](../phase2-decisions.md).

## Context

Every result so far is for a trip with one connection. A visitor with three flights gets the first two looked up, and the third listed as "also found". Multiplying two connection rates would be wrong, because the two connections share a flight and a day: bad weather often breaks both. The honest figure counts the days on which the whole trip worked.

Measured on the data period (July 2024 to June 2025), in the government's 10% ticket sample:

| Sampled passengers on the routing | Routings sold | Trips with workable usual times | Share of two-stop passengers |
|---|---|---|---|
| 30 or more (the one-stop minimum) | 568 | about 1,900 | 3.6% |
| 10 or more | 6,965 | about 19,000 | 17% |
| 5 or more | 25,159 | about 61,000 | 33% |

The trips in this table are estimates from usual times, before checking that all three flights connect on enough days. The build at 10 or more gives 10,289 covered trips on 2,388 airport pairs, 1,050 of them without a one-stop itinerary.

Trips with three stops: no routing reaches 30 sampled passengers.

## Clarifications

### Session 2026-12-16

Recommended answers, adopted directly (decisions D37 to D42).

- Q: Which routings count as sold? → A: 10 or more sampled passengers over the period (about 100 real ones). The minimum shows only that the routing is really sold. How reliable a result is depends on the number of days, which keeps its minimum of 30.
- Q: Which connecting airports? → A: Any. The 7 analyzed hubs limited the number of one-stop trips; the sold routings already limit this feature.
- Q: What does "worked" mean for a trip? → A: On that day, both connections worked by the one-stop rule: no flight cancelled or diverted, and enough time at each stop. Each failed day is counted once, at the first connection that failed.
- Q: Where is a two-stop trip shown? → A: In "Find a trip", as a card that opens to its details. Not on the map or in the explorer.
- Q: What if the three flights are not a covered trip? → A: The page says so, shows each flight's own record, and offers to look up each of the two connections. It never combines their rates.
- Q: Which flights of a longer booking are looked up? → A: Of four, the first two, with the other two offered as the way back: most four-flight bookings are a one-stop trip there and back. Of five or more, the first three.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Look up three flights (Priority: P1)

A visitor pastes a booking with three flights, or opens a link with three flight numbers. The page shows on what share of days the whole trip worked, and which connection failed more often.

**Why this priority**: it is the question a visitor with a two-stop booking has, and today only part of it is answered.

**Independent Test**: look up three fixture flights that form a covered trip. Compare the rate, the days and each connection's failures with hand-computed values.

**Acceptance Scenarios**:

1. **Given** three flights that form a covered trip, **When** they are looked up, **Then** the page shows the share of days the whole trip worked with its sample and period, the usual times, and the layover at each stop.
2. **Given** that trip, **When** its details are opened, **Then** the page shows on how many days the first connection failed, on how many the second failed after the first had worked, each connection's own share of days, and the results by month.
3. **Given** three flights in another order than flown, **When** they are looked up, **Then** the trip is found and the page says that the order was different.
4. **Given** three flights that are in the data but form no covered trip, **When** they are looked up, **Then** the page says so and why that happens, shows each flight's own record, and offers each connection as its own lookup. No combined figure is shown.
5. **Given** a date in the period, **When** the trip is looked up, **Then** each match says whether it was scheduled to connect that day, or why that is not known, and whether the flights had these numbers that day. **Given** a date outside it, **Then** the same calendar month's history is shown, labelled as history.
6. **Given** a text with exactly four flight numbers, **When** it is read, **Then** the first two are looked up and the other two are offered together. **Given** a text with five or more, **Then** the first three are looked up and the rest are offered.

### User Story 2 - Browse two-stop trips between two airports (Priority: P2)

A visitor chooses two airports. Below the one-stop itineraries, or instead of them when there are none, the page lists the covered two-stop trips, the most reliable first.

**Why this priority**: 1,050 airport pairs have covered two-stop trips but no covered one-stop itinerary. For them the page says "not covered" today.

**Independent Test**: browse a fixture pair with both kinds, one with only two-stop trips, and one with neither.

**Acceptance Scenarios**:

1. **Given** a pair with both kinds, **When** it is chosen, **Then** the two-stop trips have their own heading and count after the one-stop list, and the two are never ranked together.
2. **Given** a pair with only two-stop trips, **When** it is chosen, **Then** the airports are offered in both fields, and the page says that no one-stop itinerary is covered and lists the two-stop trips.
3. **Given** a pair without two-stop trips, **When** it is chosen, **Then** nothing about two stops is shown beyond the existing message.

### Edge Cases

- **The trip passes midnight at a stop:** the matching uses exact instants, as for one stop, so the next day's flight is matched.
- **The middle flight is cancelled:** both connections fail. The day is counted once, at the first.
- **The trip is partly outside the period:** the day is left out, as for one stop. This happens on the last days and, for trips from Guam across the date line, on the first.
- **One flight number flies two of the flights:** the trip is found when the three numbers are written as a list or in a link.
- **A flight with a data-quality problem:** the day is left out and counted as excluded.
- **Both stops at the same airport, or a return to the origin:** never a trip.
- **The data service is asleep, unreachable or the device is offline:** two-stop trips are not among the saved examples. The page says that they need the data service, and offers Retry.
- **Fewer than 30 days:** no rate, as for one stop.

## Requirements *(mandatory)*

### Functional Requirements

**Calculation**

- **FR-001**: The pipeline MUST take the sold two-stop routings from the ticket sample's trips with exactly three flights: the four airports and the selling airline of each flight, with 10 or more sampled passengers over the period.
- **FR-002**: Each connection MUST follow the one-stop rules: the same marketing airline or a listed partner pair, the minimum connection time of that airport and pair, and the maximum layover.
- **FR-003**: A trip MUST be covered only when all three flights connected on at least 60% of the period's days (the one-stop recurrence rule, for the whole trip).
- **FR-004**: A trip MUST count as working on a day only when both connections worked that day by the one-stop rule, from the actual times of that same day's flights. Rates of separate connections MUST NOT be multiplied or otherwise combined.
- **FR-005**: Each paired day that did not work MUST be counted exactly once: at the first connection if it failed, otherwise at the second. The worked days and both failure counts MUST add up to the paired days.
- **FR-006**: For each connection, its own share of days MUST be given on the same paired days, labelled as that connection alone.
- **FR-007**: No rate below 30 paired days, for the trip, a connection or (below 20 days) a month, as in the existing rules.

**Service**

- **FR-008**: The service MUST answer a lookup of three flight numbers with an optional date, and a list of the covered two-stop trips between two airports in feasibility order. Every count is precomputed.
- **FR-009**: The covered airports MUST include those that only two-stop trips serve, and say which arrivals are reached only or also with two stops.
- **FR-010**: Existing answers for one or two flights MUST NOT change.

**Page**

- **FR-011**: Every two-stop rate MUST be shown with its sample, period and definition ("the whole trip worked").
- **FR-012**: The paste box and the link format MUST accept three flights. Of four pasted flights, the first two MUST be looked up and the other two offered together; of five or more, the first three, with the rest offered.
- **FR-013**: One-stop and two-stop results MUST be shown in separate lists, never ranked or compared with each other.
- **FR-014**: The parameters (the sold minimum, and the rules used) MUST be published in the service's metadata and the methodology, as for the fallbacks (D24).
- **FR-015**: The new states MUST meet the accessibility, phone-layout and performance budgets of feature 007.

### Key Entities

- **Sold two-stop routing**: four airports, three selling airlines, sampled passengers.
- **Two-stop trip**: three flights (schedule slots) through two connecting airports, with usual times, layovers, results and monthly results.
- **Connection result**: one of a trip's two connections: its own share of days, and the failed days counted at it.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Every trip's counts equal an independent recount from the flight data on the fixture, and on a sample of at least 200 trips of the full data.
- **SC-002**: For every trip, the worked days and the two failure counts add up to the paired days, and the trip's rate is never above either connection's own rate. Checked on all trips.
- **SC-003**: 95% of two-stop lookups and lists answer within 100 ms locally (the existing limit for 1 second when live).
- **SC-004**: The published database stays within the hosting plan's limits: 1 GB on disk, and the service within 512 MB of memory.
- **SC-005**: The new states pass the automated accessibility and keyboard checks, and the bundle stays within its budget.

## Assumptions

- The tables are added by the search step, with no change to the data version or the one-stop results (D8, D24).
- A sampled passenger count is of the ticket sample (10%), summed over four quarters.

## Out of Scope

- Three or more stops: no routing reaches even the one-stop minimum.
- Two-stop trips on the map, in the explorer, with the transfer-time slider, or in the offline copy.
- Confidence intervals between two-stop trips, faster alternatives and buffers for them.
- Suggesting a one-stop trip as better than a two-stop one, or the reverse.
- More hubs for one-stop trips, and a longer period (`more-data`).

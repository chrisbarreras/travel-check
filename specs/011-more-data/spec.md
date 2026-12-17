# Feature Specification: More Data

**Feature Branch**: `011-more-data`

**Created**: 2026-12-16

**Status**: Draft

**Input**: Phase 2 feature `more-data` from docs/roadmap.md and decision D1: "More hubs and a longer data period." Also the points that earlier reviews deferred to this feature.

The owner asked on 2026-12-15 for Phase 2 to run unattended. Recommended decisions are adopted and logged in [specs/phase2-decisions.md](../phase2-decisions.md).

## Context

A visitor who looks up a booking is often told that it is not covered, for two reasons:

- **Old data.** The results use flights from July 2024 to June 2025. Airlines have changed many flight numbers and times since.
- **Few hubs.** One-stop trips are analyzed only through 7 hubs. These carry 52% of the one-stop passengers in the ticket sample.

Measured on the 420,384 connections that were scheduled on 2026-10-14 and are sold often enough:

| Data period | Flights of that day seen on 30 or more days | Connections that meet on 60% of days |
|---|---|---|
| July 2024 to June 2025 (today) | 34% | 25.5% |
| September 2025 to August 2026 | 50% | 28.1% |
| October 2025 to September 2026 | 57% | 29.6% |
| **November 2025 to October 2026** | **66%** | **32.6%** |
| November 2024 to October 2026 (24 months) | 67% | 26.3% |

A longer period covers fewer connections, because a connection must meet on 60% of all its days and schedules change. So this feature takes **newer** months, not more of them.

Analyzing every connecting airport instead of 7 hubs raises the covered trips from 146,444 to 239,320 on today's period, through 102 airports and on 29,691 airport pairs (24,297 today).

The three sources do not end together. On-time data is published to October 2026, the passenger counts in hand end in August 2026, and the ticket sample ends in June 2025.

## Clarifications

### Session 2026-12-16

Recommended answers, adopted directly (decisions D47 to D50).

- Q: Which period? → A: The latest 12 months of on-time data, November 2025 to October 2026.
- Q: What about the ticket sample, which ends in June 2025? → A: Its latest four quarters are used only to decide which routings are really sold. No rate, count of days or delay comes from it. Its own period is stated wherever it is mentioned.
- Q: Which connecting airports? → A: Every airport through which a routing is sold often enough, as for two-stop trips (D38).
- Q: Do the example routes change too? → A: Yes. The examples and the service always use the same period, so a visitor never compares two periods.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Results from recent flights (Priority: P1)

A visitor looks up flights they will take soon. The numbers come from the latest year of flights, and the page names that period.

**Why this priority**: it doubles the share of current flights that the site knows.

**Independent Test**: look up a connection that was scheduled in October 2026 but not in June 2025. It is found, with its sample and the new period.

**Acceptance Scenarios**:

1. **Given** any result, **When** it is shown, **Then** its period is November 2025 to October 2026, in the examples, the search and the explorer alike.
2. **Given** a date in the new period, **When** a trip is looked up, **Then** the answer is about that day. **Given** a date outside it, **Then** the same calendar month's history is shown, labelled as history.
3. **Given** the page that explains the numbers, **When** it is read, **Then** it names each source's own period, and says that the ticket sample only decides which connections are included.
4. **Given** no connection to the service, **When** the example routes are opened, **Then** they work from the saved copy, with the same period as the service.

---

### User Story 2 - Connections at any airport (Priority: P2)

A visitor connects at an airport outside the 7 hubs, for example Detroit or Salt Lake City. The connection is covered like any other.

**Why this priority**: it adds about 60% more covered trips, but the newer period matters for every visitor.

**Independent Test**: on the fixture, a sold connection at an airport that is not a selected hub is found, listed and counted. The same connection below the sold minimum is not.

**Acceptance Scenarios**:

1. **Given** a connection at any airport that is sold often enough and meets on enough days, **When** it is looked up or browsed, **Then** it is found with its rate, sample and period.
2. **Given** two flights that meet at an airport without any routing sold often enough, **When** they are looked up, **Then** the page says that, without naming a list of hubs.
3. **Given** the choice of hubs for a pair, **When** it is opened, **Then** it offers every connecting airport of that pair.

---

### User Story 3 - Honest answers about one day (Priority: P3)

A visitor looks up a one-stop trip with a past date. The page says only what is known about that day.

**Why this priority**: the reviews of feature 010 found these faults in the older one-stop answers. They affect only lookups with a past date.

**Independent Test**: look up a fixture trip on a day with a cancelled flight, on a day with missing actual times, and on a day outside the data on one side of the trip.

**Acceptance Scenarios**:

1. **Given** a day on which the flights were scheduled to connect, **When** the trip is looked up, **Then** the page says "scheduled to connect" and that it does not show how the day went. It never says "connected".
2. **Given** a day that is left out because actual times are missing, **Then** the page says so, and not that the connection did not operate.
3. **Given** a day on which part of the trip lies outside the data, **Then** the page says that this is not known.

### Edge Cases

- **A trip with days only in part of the period**: the recurrence rule and the minimum sample apply unchanged.
- **The days on which clocks change** (2026-03-08, 2025-11-02): times follow the time-zone rules of the period's dates.
- **A shared link to a trip that is no longer covered**: the existing message for an uncovered trip, with the flights' own records.
- **An address of an example route that is no longer an example**: the route is loaded from the service.
- **Known disruptions**: the labelled events are those of the new period, each with an official source.
- **A link with the same flight number twice**: it is looked up as two flights, as offered by the page.

## Requirements *(mandatory)*

### Functional Requirements

**Data**

- **FR-001**: All on-time results MUST use the 12 months from November 2025 to October 2026.
- **FR-002**: Sold routings MUST come from the latest four published quarters of the ticket sample (2024 Q3 to 2025 Q2). They MUST be used only to include or leave out routings.
- **FR-003**: Passenger counts per airport MUST be used only for the score that describes the main hubs, from the latest 12 months in hand (September 2025 to August 2026).
- **FR-004**: Each source's own period MUST be stated in the configuration, the manifest and the methodology. The ticket sample's period MUST be given with every answer, as today.
- **FR-005**: One-stop trips MUST be built through every airport with a routing that reaches the sold minimum. All other rules stay: 60% recurrence, layover limits, partner pairs, 30-day minimum sample.
- **FR-006**: Every source file MUST be pinned by checksum, and a run from the same files MUST give identical output.
- **FR-007**: The disruption notes MUST cover the new period, with an official source for each.
- **FR-008**: The parameters of the fallbacks (D24) and of two-stop trips (D37) MUST be in the configuration. A change of the two-stop sold minimum MUST take effect without deleting files by hand.

**Answers**

- **FR-009**: A dated one-stop answer MUST tell apart: scheduled to connect and counted; scheduled but not counted; not known, because part of the trip is outside the data; not scheduled to connect.
- **FR-010**: No text may say or suggest that a connection worked on a given day.
- **FR-011**: The reason "this airport is not analyzed" MUST be replaced by the true one: no one-stop trip through it is both sold and flown often enough.
- **FR-012**: A link with two equal flight numbers MUST be looked up as two flights.

**Examples and page**

- **FR-013**: The example routes MUST be rebuilt from the new data by the existing selection rules, and the offline copy with them.
- **FR-014**: The service and the examples MUST have the same data version when the feature is released.
- **FR-015**: The accessibility, phone-layout and performance budgets of feature 007 MUST hold.

### Key Entities

- **Source period**: the months of one source, and what the source is used for.
- **Connecting airport**: an airport with at least one routing sold often enough.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: At least 60% of the flights scheduled on 2026-10-14 are known on 30 or more days (34% today).
- **SC-002**: The service covers at least 200,000 one-stop trips (146,444 today).
- **SC-003**: The database stays below 1 GB, and the service below 512 MB of memory under the benchmark's load.
- **SC-004**: 95% of every kind of request answer within 100 ms locally (the existing limit for 1 second when live).
- **SC-005**: A recount by separate code from the flight data agrees for every sampled trip, with one and with two stops.
- **SC-006**: No page, document or answer still gives the old period for current results.

## Assumptions

- A routing sold in 2024 and 2025 is still sold if both flights are still scheduled on 60% of days. If an airline has since stopped selling it as one ticket, it may be covered wrongly. The methodology says so.
- Routings that are new since June 2025 are missing until the ticket sample catches up.
- The rebuild runs on the development computer, as before. Its duration is not a requirement.

## Out of Scope

- A period longer than 12 months, or a different recurrence rule. Comparing years belongs to Phase 3 (`model-validation`).
- Automatic monthly updates.
- The outcome of a single past day (D46).
- New kinds of statistics.

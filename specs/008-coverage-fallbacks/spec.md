# Feature Specification: Coverage Fallbacks

**Feature Branch**: `008-coverage-fallbacks`

**Created**: 2026-12-16

**Status**: Draft

**Input**: Phase 2 feature `coverage-fallbacks` from docs/roadmap.md and decision D1. When an itinerary is not covered, the app says why in plain words and never shows a guessed number. It offers what is known, each labelled for what it is:
- each flight's own history;
- a hub-level figure for similar connections;
- covered alternatives on the same route;
- honest small-sample counts below the minimum sample.

The owner asked on 2026-12-15 for Phase 2 to run unattended. Recommended decisions are adopted and logged in [specs/phase2-decisions.md](../phase2-decisions.md).

## Context

Feature 007 finds covered itineraries by airports or flight numbers. When a search finds nothing covered, the page names what failed, but offers little else:
- a number not in the data;
- two flights that do not form a covered itinerary;
- a pair with no covered itinerary.

An itinerary with fewer than 30 paired days shows "insufficient data" and its count, and nothing more.

The data holds more that is honest to show:
- **Every reported flight's own record** over the year. 222,038 flight-number legs; the median one flew on 14 days, a tenth on 85 or more.
- **The results of every covered itinerary**, which can be pooled by hub, layover length and time of day.
- **The observed counts** of thin itineraries.

The constitution (v1.2.1, Principle I) allows raw counts below the minimum sample only under strict conditions:
- above a configured floor;
- labelled as too few for a rate;
- with a plain-language uncertainty range;
- never as a percentage, ranking or comparison.

## Clarifications

### Session 2026-12-16

The owner asked for recommended decisions to be adopted directly. Each is also in the decision log (D19 to D23).

- Q: What is "a flight's own history"? → A: For one flight number on one leg (airline, number, origin, destination), over the data period:
  - the days it flew as scheduled;
  - how many of those arrived less than 15 minutes after schedule (the U.S. DOT on-time standard);
  - how many were cancelled, and how many diverted.

  The minimum sample is 30 scheduled days. Below it, small-sample counts apply (FR-008). It is labelled as that flight's record, not the connection's.
- Q: What does the hub-level figure pool? → A: The connection feasibility of every covered itinerary at the same hub, in the same layover band and the same arrival time of day. All their paired days and feasible days are added up.
  - **Layover bands:** under 45 min, 45–59, 60–89, 90–119, 120 min or more.
  - **Time of day:** the inbound arrival at the hub, with morning, afternoon and evening as in feature 007.
  - **Minimum:** at least 3 itineraries and 30 paired days.
  - **Labelling:** "not specific to these flights".
- Q: What small-sample floor and uncertainty range? → A:
  - **Floor:** 5 observed days.
  - **Range:** the 95% Wilson interval, written as "roughly between a and b in 10 days", with a and b rounded outward to whole tenths.
  - **Where:** lookup results and browse rows. The explorer's detail view keeps "insufficient data" with its counts until a later feature.
- Q: When two flights in the data form no covered itinerary, what reasons are given? → A: The first that applies, judged from the flights' usual schedules:
  1. they do not meet at an airport;
  2. the meeting airport is not one of the 7 analyzed hubs;
  3. the usual layover is outside the analyzed limits (the minimum connection time to 4 hours);
  4. otherwise, the connection is not sold as one ticket often enough in the ticket sample, or did not connect on enough days.

  The page says which one applies, never a guessed rate.
- Q: Which covered alternatives are offered? → A: The covered itineraries between the first flight's origin and the second flight's destination, the most reliable first, up to 5, with a link to the full browse list. For a pair with no covered itinerary in browse: the reverse direction if it is covered, and nothing invented.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See what is known about flights that are not covered together (Priority: P1)

A visitor pastes two flight numbers that are both in the data but do not form a covered itinerary. The page says why, shows each flight's own record over the year, shows how similar connections at that hub worked, and lists covered alternatives between the same two airports.

**Why this priority**: it is the most common dead end after feature 007, and the data can still answer much of the visitor's question honestly.

**Independent Test**: look up two fixture flights that meet at a covered hub but are not a built itinerary, and two that meet at an uncovered airport. Check each reason, each flight's record and the hub figure against hand-computed values, and check that the alternatives come from the right pair.

**Acceptance Scenarios**:

1. **Given** two flights that do not meet at an airport, **When** they are looked up, **Then** the page says where each arrives and leaves from. It shows each flight's own record, and no hub figure.
2. **Given** two flights that meet at an airport that is not an analyzed hub, **When** they are looked up, **Then** the page says connections there are not analyzed and names the analyzed hubs. Each flight's record is shown.
3. **Given** two flights that meet at an analyzed hub within the layover limits but form no covered itinerary, **When** they are looked up, **Then** the page says the connection is not covered, and why such connections are left out (FR-004). It shows:
   - each flight's record;
   - the hub figure for that layover band and time of day, labelled as not specific to these flights;
   - up to 5 covered alternatives between the same two airports.
4. **Given** a flight with fewer than 30 scheduled days but at least 5, **When** its record is shown, **Then** it is given as counts, for example "arrived on time on 6 of the 7 days we saw — too few days for a rate", with the plain-language range. It never shows a percentage.

---

### User Story 2 - See a single flight's record (Priority: P1)

A visitor looks up one flight number. Besides the covered itineraries that use it (feature 007), the page shows that flight's own on-time record for each leg it flew under that number.

**Why this priority**: many visitors check one flight, and its own record is the most direct answer the data holds.

**Independent Test**: look up a fixture number that flew on two legs, and check that each leg's record has its counts, sample and period.

**Acceptance Scenarios**:

1. **Given** one flight number in the data, **When** it is looked up, **Then** each leg it flew in the period is shown with:
   - its usual departure time;
   - the days it flew as scheduled;
   - the on-time arrival share with its sample (or counts, below the minimum);
   - cancellations and diversions.
2. **Given** a number on many legs (a number reused through the day), **When** it is looked up, **Then** the legs are listed in their usual order through the day, up to 10, with the total count. The legs the answer is about (compared, or on a matched itinerary) are always among the 10 (decision D28).

---

### User Story 3 - Honest small-sample feedback for thin itineraries (Priority: P2)

A visitor finds an itinerary with fewer than 30 paired days. Instead of "insufficient data" alone, the page also says what was seen, when there are at least 5 days.

**Why this priority**: hiding a small but clear pattern is also a failure of honesty (constitution I). It is lower priority because no itinerary in the current data is thin: all 146,444 have at least 218 paired days. Thin flight records are common and use the same wording, and thinner itineraries can come with `more-data`.

**Independent Test**: check thin fixture itineraries at 4, 5 and 29 paired days in a lookup and in browse. Below 5, only the count is shown. From 5, counts and a range are shown. Never a percentage, a place in the ranking, or a filter that treats it as a rate.

**Acceptance Scenarios**:

1. **Given** an itinerary with 10 paired days of which 8 worked, **When** it is shown in a lookup or browse row, **Then** the row says "insufficient data (10 days)" and "worked on 8 of the 10 days we saw — too few days for a rate; roughly between 4 and 10 in 10 days". It stays in the insufficient-data group at the end.
2. **Given** an itinerary with 4 paired days, **When** shown, **Then** only "insufficient data (4 days)" appears.

---

### User Story 4 - Why a pair has no covered itinerary, with alternatives (Priority: P3)

A visitor browses two airports with no covered itinerary. The page explains the possible reasons, as in feature 007, and also says whether the other direction is covered and which covered hubs serve each airport.

**Why this priority**: it improves an existing message, which is less common than the lookup case.

**Independent Test**: browse a fixture pair whose reverse is covered, and one whose ends are served at different hubs. Check the messages.

**Acceptance Scenarios**:

1. **Given** a pair with no covered itinerary but a covered reverse direction, **When** both are chosen, **Then** the page offers the reverse direction as a link.
2. **Given** a pair with no covered itinerary, **When** both are chosen, **Then** the page names the analyzed hubs that have covered itineraries from the origin and to the destination. It never names a guessed figure.

### Edge Cases

- **A flight number on several legs:** each leg has its own record; records are never added across legs.
- **A flight whose arrival time is missing** on a day it was not cancelled or diverted: that day is excluded from the on-time count, and the exclusion is stated.
- **No hub figure** for a hub, band and time of day that does not meet the pooled minimum: the page says there are too few similar connections, never a rate.
- **The pasted pair is in reverse order** and meets in reverse: as feature 007, the order is swapped and the page says so before giving the reasons.
- **A number not in the data:** unchanged from feature 007. There is no record to show, and the page says so.
- **A date** with a lookup: records and hub figures are full-period. The page labels them so, and for a date outside the period it does not present them as a forecast.

## Requirements *(mandatory)*

### Functional Requirements

**Each flight's own record**

- **FR-001**: For every flight number and leg in the data, the service MUST provide over the data period:
  - the scheduled days;
  - the arrivals less than 15 minutes after schedule;
  - the cancellations and the diversions;
  - the days excluded for a missing arrival time;
  - the usual scheduled departure and arrival times, local: the pair the flight was scheduled at most often (review round 4).

  The counts are precomputed (ADR-0017); shares and ranges are derived from them with the pipeline's own functions (ADR-0018).
- **FR-002**: The on-time arrival share MUST be shown as a rate only from 30 scheduled days. It MUST be labelled as the flight's own record ("this flight, not the connection") with its definition, sample and period. Cancellations and diversions count as not on time.

**Why not covered**

- **FR-003**: For two flight numbers in the data that form no covered itinerary, the service MUST return the first reason that applies (clarification 4, revised by D25 to add a return to the origin and airlines the builder never pairs, and by D27 to add a second flight that leaves before the first arrives), judged from the legs of both numbers: a pair of legs that meet is preferred, in the asked order first and then reversed (said on the page), then the reason closest to a connection, then the most combined days; when no legs meet, the legs each flew on the most days (revised in review round 2, decision D26).
- **FR-004**: The page MUST state that reason in plain words, with the facts behind it:
  - where each flight arrives and leaves from;
  - the meeting airport, and the analyzed hubs;
  - the usual layover, and the limits.

**Hub-level figure**

- **FR-005**: For a connection at an analyzed hub within the limits, the service MUST return the pooled figure for its hub, layover band and arrival time of day (clarification 2), when it meets the pooled minimum. Otherwise it MUST return that there are too few similar connections.
- **FR-006**: The page MUST label the hub figure as similar connections at that hub, not these flights, with the band, the time of day, the number of itineraries and days, and the period. It MUST NOT be shown as these flights' rate, ranked against itineraries, or used in a filter.

**Covered alternatives**

- **FR-007**: For two flights that form no covered itinerary, the service MUST return up to 5 covered itineraries between the first flight's origin and the second flight's destination, in feasibility order, with the total. The page MUST link to the full browse list for that pair.

**Small samples**

- **FR-008**: For an itinerary or a flight record whose sample is below the 30-day minimum and at least the small-sample floor (5 days), the service MUST provide the observed counts and the 95% Wilson interval, as whole tenths rounded outward. The page MUST word it as counts, labelled as too few for a rate, with "roughly between a and b in 10 days". It MUST never show a percentage, rank it or use it in a filter or comparison. Below the floor, only "insufficient data" and the count are shown: no outcome of any kind, cancellations and diversions included. From the floor up, a flight record's cancelled and diverted days are shown as counts under its small-sample line (decision D28).
- **FR-009**: The small-sample floor and the other fallback parameters (the on-time threshold, the layover bands, and the pooled minimums) MUST be set in one place in the pipeline, published with the data in the service's metadata, and documented in the methodology (decision D24).

**Browse**

- **FR-010**: For a pair with no covered itinerary, the page MUST:
  - offer the reverse direction when it is covered;
  - name the analyzed hubs with covered itineraries from the origin and to the destination.

**Contract, service and checks**

- **FR-011**: Every new response shape MUST be defined once in the shared contract, with generated browser types, and CI MUST check that they are current (constitution IV). The response-time target and request limits of feature 006 MUST still hold.
- **FR-012**: Every count MUST be precomputed by the pipeline from the data; values derived from counts (shares, small-sample ranges, reasons) use the pipeline's own functions (ADR-0018). All are tested against hand-computed fixtures:
  - the flight records;
  - the hub pools;
  - the small-sample intervals.

  The Wilson interval MUST share one set of test cases between the pipeline and any browser formatting (constitution II).
- **FR-013**: The new messages MUST meet the accessibility, phone-layout and performance budgets of feature 007.

### Key Entities

- **Flight record**: one flight number on one leg over the period. It holds the scheduled days, on-time arrivals, cancellations, diversions, excluded days, and the usual departure and arrival times.
- **Hub pool**: one hub, layover band and arrival time of day. It holds the itineraries, paired days and feasible days pooled over the covered itineraries in it.
- **Small sample**: the observed days, the days that worked (or arrived on time), and the interval as tenths.
- **Not-covered reason**: one of no meeting airport, hub not analyzed, layover outside the limits, or not sold or too rare. Each has its facts.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For every pair of numbers that are both in the data but form no covered itinerary, the page gives a reason and each flight's record. Checked on a fixture set covering each reason, and on 1,000 random pairs from the full data with no error.
- **SC-002**: Every flight record and hub pool equals a recount from the flight data on the fixture, and on a sample of the full data in the validator.
- **SC-003**: No number below the 30-day minimum is shown as a percentage anywhere. Checked by component tests on records, pools and itineraries at 4, 5, 29 and 30 days.
- **SC-004**: The new lookup responses stay within 1 second at the 95th percentile once awake. Measured locally at the 100 ms limit, as in feature 007.
- **SC-005**: The new states pass the automated accessibility and keyboard checks, and the bundle stays within its budget.

## Assumptions

- The tables are added by the search step (`serve-search`, decision D8) without changing the data version or the route documents.
- "On time" follows the DOT standard: arrival less than 15 minutes after schedule, cancelled and diverted flights not on time.
- The hub pool uses the itineraries' full-period results already published. It is a new statistic with its own definition, written in the methodology.
- The usual leg of a number is the origin and destination it flew on the most days.

## Out of Scope

- Small-sample feedback in the explorer's detail view and list (a later change; the explorer keeps "insufficient data" with counts).
- International legs, other data sources, and live status.
- Two or more stops (`multi-stop`), and more hubs or a longer period (`more-data`).
- Any prediction for future dates, and per-flight delay distributions beyond the on-time share.
- The PWA, domain and app stores (`installable-app`).

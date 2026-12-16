# Feature Specification: Route Search

**Feature Branch**: `007-route-search`

**Created**: 2026-12-15

**Status**: Draft

**Input**: User description: "Phase 2 feature route-search from docs/roadmap.md: let visitors find any covered itinerary instead of only the 12 showcase routes and addresses they already know, through browse controls, a paste box that reads flight numbers, and a shareable link format." The owner asked on 2026-12-15 for Phase 2 to run unattended, adopting the recommended option for each decision and logging it in [specs/phase2-decisions.md](../phase2-decisions.md).

## Context

Since feature 006 (risk API), every one of the 146,444 built one-stop itineraries on 24,297 origin/destination pairs can be opened by its address, for example `?route=ABE-ABQ`. A visitor still has to know that address, though. The page itself offers only the 12 showcase routes. This feature adds the ways to find the rest:

- **Browse:** pick a departure and an arrival airport, optionally narrow the list, and open an itinerary.
- **Paste:** paste text that contains flight numbers, for example from a booking site or a confirmation email, and go straight to the matching itinerary.
- **Link:** a shareable address that runs the same lookup, for example `/check?flights=DL988,DL1497&date=2025-03-14`.

In the data, an itinerary is a recurring pair of scheduled flights at a hub (ADR-0014). The flight numbers on those flights can change during the year, and the data records the numbers each day actually used. The flights are those reported to the U.S. Bureau of Transportation Statistics. Each is recorded under the marketing airline that reports it and that airline's flight number, for example a regional flight sold as Delta. Numbers that other airlines sell on the same flight (codeshares) are not recorded.

## Clarifications

### Session 2026-12-15

The owner asked for recommended decisions to be adopted directly. Each answer below is the recommended option; each is also in the decision log.

- Q: What does the browse list show for a pair: every itinerary or a page of them? → A: Every covered itinerary on the pair. The largest pair has 63, small enough to show in full, ordered by connection feasibility, with insufficient-data itineraries last.
- Q: How does a date narrow the browse results? → A: Inside the data period, a date keeps only itineraries that operated as a connection on that date. Outside it (in the future or before July 2024), it keeps every itinerary and shows each one's history for the same calendar month, labelled as history (FR-010).
- Q: What does "minimum connection feasibility" filter on? → A: The itinerary's full-period rate. An itinerary with insufficient data is kept only when no minimum is set. The filter never treats "insufficient data" as zero or as a pass.
- Q: How many flight numbers does the paste box accept, and in what form? → A: Two flight numbers in travel order (one connection), each as an airline code and a number, with or without a space or leading zeros ("DL 988", "DL0988", "dl988"). A single flight number lists the covered itineraries that use it. Three or more say that itineraries with two or more stops come later.
- Q: When a pasted pair matches no itinerary, what does the page offer? → A: It says which part failed: a number not in the data (possibly a codeshare), two flights that exist but are not a covered connection, or a date when they did not connect. It offers the covered itineraries that use either flight. Each flight's own history and hub-level figures come in `coverage-fallbacks`.
- Q: Does search work while the data service sleeps? → A: Browse and lookup need the service. While it wakes, the search says so (as feature 006 does for routes), and the 12 showcase routes remain listed from the static files with their itineraries findable by flight number from those files.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Browse itineraries between two airports (Priority: P1)

A visitor wants to see how reliable the one-stop connections between their home airport and a destination have been. They type part of a city or an airport code, choose the departure and arrival airports, and see every covered itinerary between them. Each one shows its connection feasibility, its hub, its usual departure time and its airline. They narrow the list by airline, hub, time of day or a minimum feasibility, and open one in the explorer.

**Why this priority**: It is the main way to reach the 24,000 routes that are now covered. Without it, visitors reach only the 12 showcase routes.

**Independent Test**: Choose two covered airports and check the list matches the itineraries of that pair, in the stated order. Then apply each filter and check the list shrinks exactly as defined. Open one result and check the explorer shows that itinerary.

**Acceptance Scenarios**:

1. **Given** the visitor types "Little" or "LIT", **When** they look at the suggestions, **Then** Little Rock (LIT) is offered, and only covered airports are offered.
2. **Given** a departure and an arrival airport with covered itineraries, **When** both are chosen, **Then** every covered itinerary between them is listed, ordered by connection feasibility (highest first, insufficient data last). Each row shows its rate with its sample, its hub, its usual departure and arrival times, and its airline.
3. **Given** the list, **When** the visitor filters by airline, hub, time of day or minimum feasibility, **Then** only itineraries meeting every filter remain, and the page says how many of the pair's itineraries are hidden.
4. **Given** a pair with no covered itinerary, **When** both airports are chosen, **Then** the page says no one-stop itinerary is covered between them and why that can happen (no sold routing through the covered hubs, or too few connecting days). It does not show an empty table alone.
5. **Given** a result, **When** the visitor opens it, **Then** the explorer shows that route with that itinerary selected, at an address they can share.

---

### User Story 2 - Find an itinerary from pasted flight numbers (Priority: P1)

A visitor is looking at a booking with two flights, for example on an airline's site or in a confirmation email. They copy the text, paste it into the search, and the page finds the covered itinerary with those flights. It shows its connection feasibility over the year, or for the same month when the travel date is in the future.

**Why this priority**: Most visitors arrive with a specific trip in mind, and copying flight numbers is quicker than recreating it with airports and times. It also matches how the roadmap and the Phase 1 mockup present the product.

**Independent Test**: Paste text containing the flight numbers of a known itinerary, with and without a date, and check the page opens that itinerary. Paste a codeshare number, a number absent from the data, and two flights that never connect, and check each message says exactly which part failed.

**Acceptance Scenarios**:

1. **Given** pasted text containing "DL 988" and "DL1497" among other words, **When** the visitor submits it, **Then** the page reads both numbers in order and shows the covered itinerary they form, with the itinerary opening in the explorer.
2. **Given** pasted text with a date ("Mar 14, 2025", "2025-03-14" or "14 March 2025"), **When** it is read, **Then** the page uses that date: inside the data period, it matches the flight numbers used on that day; outside it, it shows the same calendar month's history, labelled as history.
3. **Given** a number the data does not contain, **When** it is looked up, **Then** the page says the number is not in the U.S. on-time data for the period. It explains that this happens with codeshare numbers sold by another airline, with flights outside the U.S. and with flights newer than the data. It suggests looking up the operating airline's number. It never shows a guessed result.
4. **Given** two numbers that are both in the data but do not form a covered connection, **When** they are looked up, **Then** the page says so and lists the covered itineraries that use either flight.
5. **Given** a single flight number, **When** it is looked up, **Then** the page lists the covered itineraries that use that flight.
6. **Given** text the page cannot read any flight number from, **When** it is submitted, **Then** the page says no flight number was found and shows the accepted forms.

---

### User Story 3 - Share a lookup as a link (Priority: P2)

A visitor wants to send someone the result for their trip. They copy the address of the lookup, for example `/check?flights=DL988,DL1497&date=2025-03-14`, and the person opening it sees the same lookup and result.

**Why this priority**: It makes results shareable and lets other sites or emails link straight to a check. It reuses the lookup of User Story 2.

**Independent Test**: Open lookup addresses for a found itinerary, a not-found number and a future date, and check each shows the same result as the paste box for the same input.

**Acceptance Scenarios**:

1. **Given** a lookup in the paste box, **When** it finishes, **Then** the address changes to the lookup's link, without reloading the page.
2. **Given** a lookup link, **When** it is opened, **Then** the same lookup runs and shows the same result.
3. **Given** a link with an unreadable flight list or date, **When** it is opened, **Then** the page says what could not be read and shows the search, never an error page.

---

### User Story 4 - Search while the data service is asleep or unreachable (Priority: P3)

A visitor opens the search when the free-tier data service has been asleep. The search says it is waking the service and finishes when the service answers. Meanwhile, and whenever the service is unreachable, the 12 showcase routes stay available from the static files.

**Why this priority**: It keeps the free tier usable (feature 006) without hiding the showcase, which works offline.

**Independent Test**: Delay or block the service's answers in a test and check the waking message, the showcase fallback and the final "unavailable" state with Retry.

**Acceptance Scenarios**:

1. **Given** the service takes over one second to answer, **When** the visitor searches, **Then** the page says it is waking the data service, as the route view does.
2. **Given** the service is unreachable after the waking limit, **When** the search gives up, **Then** it says the search is unavailable right now, offers Retry, and still lists the showcase routes. Flight numbers of showcase itineraries are still found from the static files.

---

### Edge Cases

- **Flight numbers that changed during the year:** without a date, a number matches every itinerary whose flight used that number on any day, and each result says on what share of days it carried that number. With a date in the period, the itineraries whose flights carried those numbers that day are preferred. When the numbers were not on the flights that day (for example an old number after a change), the itinerary still matches, and the page says the numbers were not on those flights that day and whether it connected (amended after review round 1, decision D18).
- **The same number twice on one day** (a flight number flown on two legs, such as a through flight): the pair is matched by airport order, inbound into the hub then outbound from it.
- **Flights in the wrong order:** if reversing the two numbers gives a covered itinerary, the page shows it and says the order was swapped.
- **A date when the itinerary did not operate as a connection** (inside the period): the page says so and shows the itinerary's full-period result, labelled as such.
- **A date far outside the period** (any year): only the calendar month is used, labelled with the period's month it comes from, for example "history for March 2025".
- **The month has insufficient data:** "insufficient data" for the month, with its sample, never a rate. The full-period result is shown beside it, labelled.
- **Same airport chosen as departure and arrival:** the arrival choice excludes it.
- **Pasted text with many numbers** (for example a whole itinerary email with return flights): the first two numbers in the text form the lookup. The page says it used those two and lists the others for the visitor to choose instead.
- **Airline codes typed as names** ("Delta 988"): the common names of the airlines in the data are read as their codes.
- **A flight-number lookup with no date on a route with insufficient data:** the itinerary opens with "insufficient data" and its counts, as in feature 006.

## Requirements *(mandatory)*

### Functional Requirements

**Browse**

- **FR-001**: The page MUST offer departure and arrival airport choices among the covered airports. Each airport is shown with its city and code and can be found by typing part of either. Only airports with at least one covered itinerary in that direction are offered.
- **FR-002**: For a chosen pair, the page MUST list every covered itinerary between them. It is ordered by full-period connection feasibility, highest first, then by more paired days. Itineraries with insufficient data come last. Each row MUST show:
  - the rate with its sample ("worked on 207 of 269 days") or "insufficient data" with its sample;
  - the hub and the airline or airlines;
  - the usual departure and arrival times in local time and the usual layover.
- **FR-003**: The list MUST be filterable by airline, by hub, by departure time of day, and by minimum connection feasibility. Time of day is morning before 12:00, afternoon 12:00–17:59, and evening 18:00 or later, in the departure airport's local time. Filters combine. The page MUST say how many itineraries the filters hide. A minimum feasibility MUST exclude itineraries with insufficient data and say so.
- **FR-004**: A pair with no covered itinerary MUST get a plain explanation of why that happens, not an empty list alone.
- **FR-005**: Opening a result MUST show the route in the explorer with that itinerary selected, at its shareable route address (feature 006).

**Flight-number lookup (paste box and link)**

- **FR-006**: The paste box MUST read flight numbers and an optional date from free text:
  - **Flight numbers:** an airline's two-character code, or its common name, followed by 1 to 4 digits, with or without a space or leading zeros.
  - **Dates:** ISO (2025-03-14), US numeric (3/14/2025), and month-name forms in English, with or without a weekday.
  - **What it shows:** the numbers and date it read, before or alongside the result.
- **FR-007**: A lookup of two numbers MUST find the covered itinerary whose inbound flight into the hub carried the first number and whose outbound flight carried the second. Without a date, a number matches on any day of the period. With a date in the period, the matches whose flights carried those numbers that day come first; if none did, every match is shown. Each match MUST say whether the itinerary connected that day and whether its flights carried those numbers that day (amended, decision D18). Each match MUST state the share of the period's days on which its flights carried those numbers.
- **FR-008**: A lookup of one number MUST list the covered itineraries using that flight. Three or more numbers MUST use the first two and say so, listing the rest for the visitor to choose from.
- **FR-009**: When a lookup finds nothing, the page MUST say which part failed. It never shows a guessed result.
  - **A number not in the data:** with the possible reasons (another airline's codeshare number, a flight outside the U.S., a flight newer than the data, an airline that does not report). It suggests the operating airline's number.
  - **Both numbers in the data but no covered connection:** it lists the covered itineraries using either flight.
  - **A date when the itinerary did not operate as a connection:** it shows the itinerary's full-period result, labelled.
- **FR-010**: A date outside the data period MUST show the itinerary's result for the same calendar month of the period. It is labelled as history for that month, for example "In March 2025 this connection worked on 18 of 22 days", never as a prediction. The full-period result appears beside it, labelled. A month below the minimum sample MUST show "insufficient data" with its sample.
- **FR-011**: Every lookup MUST have a shareable address of the form `/check?flights=DL988,DL1497&date=2025-03-14` (`date` optional). The address updates when a lookup finishes, and opening it runs the same lookup. An unreadable address MUST show what could not be read, alongside the search.

**Service, fallback and contract**

- **FR-012**: Search and lookup MUST use precomputed data served by the existing data service. There is no computation over the full data on request (ADR-0017). It covers the airport list with cities, each pair's itinerary summaries, and the index from flight numbers to itineraries. The same response-time target (one second for a covered search once awake, feature 006 SC-004) and per-client request limits apply.
- **FR-013**: Every response shape MUST be defined once in the shared data contract, with the browser's types generated from it (constitution IV). CI MUST fail when they are stale.
- **FR-014**: While the service wakes or is unreachable, the search MUST behave as the route view does (feature 006): a waking message after one second, a limit, then "unavailable right now" with Retry. The 12 showcase routes MUST stay listed, and their itineraries findable by flight number, from the static files.
- **FR-015**: Every number shown MUST state its definition, sample and period (constitution I). A rate MUST NOT be shown below the 30-paired-day minimum.
- **FR-016**: The new controls MUST work with the keyboard and screen readers, on phone-sized screens, and keep the existing accessibility, performance and size budgets (constitution V; the Lighthouse and bundle limits of feature 003).

### Key Entities *(include if feature involves data)*

- **Covered airport**: an airport that starts or ends at least one covered itinerary. It has a code, a city, a name and its time zone.
- **Itinerary summary**: what a search row shows for one itinerary. That is its identity and route, hub, airline or airlines, usual departure, arrival and layover times, full-period result (rate with sample, or insufficient data with sample) and its monthly results.
- **Flight-number record**: one airline code and number as recorded in the on-time data. It links to the schedule slots that carried it, with the share of days and the dates it flew.
- **Lookup**: the flight numbers and optional date read from text or a link, and its outcome. The outcome is one of: found (one or more itineraries), number not in data, no covered connection, did not connect on that date, or unreadable.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For any covered pair, a visitor can go from an empty page to a chosen itinerary in the explorer in under 30 seconds, by typing at most 3 characters per airport.
- **SC-002**: For every covered itinerary, a lookup of its most common flight numbers finds it. This is checked across the full data, not a sample.
- **SC-003**: Every not-found case states which part failed (FR-009). On a fixed set of cases, none shows a guessed rate: codeshare, unknown number, no connection, wrong date, unreadable text, three numbers, reversed order.
- **SC-004**: Once the service is awake, search results and lookups appear within 1 second for 95% of requests. This is measured on the full data.
- **SC-005**: The paste box reads the flight numbers and date from at least 10 real-world text samples (airline confirmation and booking-site formats, written as fixtures without personal data), with no wrong reading.
- **SC-006**: All new controls pass the automated accessibility checks and keyboard tests. The page keeps the performance and size budgets of feature 003.
- **SC-007**: With the service unreachable, the 12 showcase routes remain listed and their flight numbers findable.

## Assumptions

- The flight numbers in the data are those of the reporting marketing airlines (including regional flights sold under a mainline code). Codeshare numbers of other airlines cannot be matched, and the page says so rather than guessing.
- Only one-stop itineraries exist in the data; lookups of three or more flights are refused politely until the `multi-stop` feature.
- Search and lookup data is precomputed by the pipeline with everything else (ADR-0017). Adding it means rebuilding and republishing the data once, which the owner's machine and the deploy job already do.
- The month-of-year comparison for dates outside the period uses the itinerary's existing monthly results. No new statistic is introduced.
- Airline names recognized in text are limited to the airlines in the data, with their common names (for example "Delta", "American", "United", "Southwest", "Alaska", "JetBlue").

## Out of Scope

- Coverage fallbacks for itineraries that are not covered: each flight's own on-time history, hub-level figures, small-sample counts below the minimum, and alternative suggestions beyond the itineraries using a pasted flight. These come in `coverage-fallbacks`.
- Itineraries with two or more stops (`multi-stop`).
- More hubs or a longer period (`more-data`).
- The custom domain, the installable app and app stores (`installable-app`).
- Fare, seat or booking information, and live flight status.
- Personal data: the pasted text is read in the browser, and only the flight numbers and date are sent to the service.

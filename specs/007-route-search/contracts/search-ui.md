# Contract: Search in the explorer

**Feature**: [../spec.md](../spec.md) · **Research**: [../research.md](../research.md) R1, R6, R7, R10

## Where it appears

- A "Find a trip" section above the explorer on the main page holds two tabs:
  - **"By airports"** (US1, browse);
  - **"By flight numbers"** (US2, the paste box).
- The address `/check?flights=…&date=…` opens the same page with the flight-number tab filled and the lookup run (US3).
- Choosing a result sets `?route=<id>&itinerary=<id>` and shows the explorer as today (FR-005).

## Pure functions (web/src/search/)

These are unit-tested without a browser.

| Function | Input → output | Tests |
|---|---|---|
| `parseTrip(text)` | free text → `TripQuery`: the flights in text order and the first date. More than two flights go in `extra`; an ambiguous date or unknown code goes in `problems` | at least 10 real-world fixtures (SC-005), plus negative cases: times, prices, confirmation codes, years, glued words |
| `parseCheckLink(search)` | `?flights=…&date=…` → `TripQuery` | malformed, empty, lower case, 3 flights |
| `checkLink(query)` | `TripQuery` → `?flights=DL988,DL1497&date=2025-03-14` | round trip with `parseCheckLink` |
| `matchAirports(airports, text)` | type-ahead by code prefix, city or name words (case-insensitive and accent-insensitive). Exact code first, then city prefix, then the rest by code | "Little", "LIT", "lit", "san" |
| `browseRows(route, filters)` | a validated `RouteFile` → `{ rows, hidden, hiddenInsufficient }`. The order follows FR-002. Filters follow FR-003; time-of-day buckets come from `schedule.dep_local_min`. A date in the period keeps only itineraries with that day in `daily.day_offset` | every filter, combinations, and "insufficient data" under a minimum |
| `showcaseLookup(routes, query)` | static showcase routes → a `Lookup`-shaped result built from `find.legs` (R10) | found, swapped, not found |
| `monthFor(date, period)` | a date outside the period → the same calendar month in the period | edges: July, June, a leap day |

## Messages (FR-009, FR-010, FR-014)

| State | Text (in a polite live region) |
|---|---|
| Read | "Read: DL 988, DL 1497 · Fri 14 Mar 2025". The numbers and date that were used |
| Extra numbers | "Used the first two flight numbers. Also found: UA 12, UA 845" (each a button that runs a lookup with it) |
| `number_not_in_data` | "<number> is not in the U.S. on-time data for <period>. This happens with another airline's codeshare number, flights outside the U.S., flights newer than the data, and airlines that do not report. Try the number of the airline that operates the flight." |
| Regional operator code | "<code> is an operating airline. Look up the number shown by the airline that sells the flight, for example Delta or United." |
| `no_covered_connection` | "Both flights are in the data, but they do not form a covered one-stop itinerary." Then the list of itineraries using either flight |
| `not_on_date` | "No covered one-stop itinerary with these flight numbers was scheduled to connect on <date>. Whether the flights connected in another way is not known here. The result over the whole period:" then the result labelled with the period. With one number, without the second sentence. Never that "these flights" did not connect: a number can fly several legs a day (specs/011 review rounds 4 to 6) |
| Date outside the period | "History for March 2025: worked on 82% of 22 days." (whole percent with the sample, as every rate on the site; aligned in review round 2) or "insufficient data (9 days)". Never "will" or "expected". The full-period result beside it is labelled |
| Swapped | "These flights are covered in the other order; showing <origin> to <dest>." For every outcome with matches (specs/011 review round 6) |
| One number, many matches | "<total> itineraries use DL988. Showing the 50 most reliable. Add the connecting flight or a date to narrow it." Also for `not_on_date`. With a date given, without "or a date" |
| Unreadable | "No flight number found. Use forms like DL 988, DL988 or Delta 988." |
| Waking | "Waking the data service, this can take up to a minute." |
| Unavailable | "Search is unavailable right now." with Retry. Showcase results follow, headed "Example routes (always available)" |

## Accessibility (FR-016)

- **Airport inputs:** an ARIA combobox with a listbox. Arrow keys move through the options, Enter chooses one, and Escape closes the list.
- **Filters:** native controls with labels.
- **Results:** a list of links.
- **Updates:** the result count and every message are announced.
- **Checks:** axe on each state, keyboard specs for the full browse and paste flows, and a phone-width visual test.

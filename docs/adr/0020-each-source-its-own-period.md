# ADR-0020: Each source has its own period; connections at any airport

- **Status:** Accepted (2026-12-16, with feature 011, `more-data`). Supersedes rule 3 (one period for all sources) of [ADR-0013](0013-sold-routings-and-connection-recurrence.md). Its rules 1 and 2 stand.
- **Date:** 2026-12-16

## Context

ADR-0013 used the same 12 months for every source. The ticket sample (DB1B) is published about 15 months after a quarter ends, so it held the on-time results back too: July 2024 to June 2025. Flight schedules change quickly. In a sample of connections scheduled on 2026-10-14, the old period had seen 34% of the flights on 30 or more days. The latest 12 months had seen 66%.

Trips were also built only through the 7 airports that the hub score selects. The score was made to find a varied set of main hubs, not to limit what a visitor can look up.

The three sources do different work. On-time records give every result. The ticket sample only says which routings are sold. Passengers per airport only take part in the hub score.

## Decision

1. **The on-time data set the period.** It is the latest 12 full months in hand: November 2025 to October 2026.
2. **The ticket sample uses its latest four quarters** (2024-3 to 2025-2). It only includes or leaves out a routing. No result is computed from it, and its quarters are stated with the data.
3. **Passengers per airport use their latest 12 months** (September 2025 to August 2026), only for the hub score.
4. **One-stop trips are built through every airport** with a routing that reaches the sold minimum. The examples are chosen from these trips, and the sensitivity checks run on them. The 7 selected hubs remain only as the report's description of the main hubs. They decide no trip, example or rate.

## Alternatives

- **Keep one period:** simple to state, but the results are up to two years old, and two thirds of today's flights are unknown to them.
- **Use 24 months:** tested. Fewer current connections qualify than with the latest 12 (26% against 33%), because a trip must connect on 60% of the period's days, and older schedules dilute that.
- **Drop the rule that a routing must be sold:** it would add trips nobody buys, the fault that ADR-0013 corrected.
- **Select more hubs (for example 30):** still an arbitrary limit. The sold minimum already decides where connections are real.

## Consequences

- Results describe recent schedules. Each update needs only new on-time months.
- A routing that has been sold only since July 2025 is missing until the ticket sample catches up. A routing that is no longer sold as one ticket stays if both flights still connect on 60% of days. The methodology says both.
- More trips take more time to build and more space: the limits are in the feature's success criteria.

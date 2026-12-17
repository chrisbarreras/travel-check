# Research: Trips with Two Stops

## R1. Reuse of the one-stop rules

**Decision:** build the distinct connections (pairs of schedule slots) of all candidate trips, run them through the one-stop matching (`itineraries.py`) and outcomes (`feasibility.py`), then join the two connections of a trip where the first one's outgoing flight-day is the second one's incoming flight-day.

**Why:** "the one-stop rule" is then the same code, not a copy. Many trips share connections, so the work is smaller: about 16,000 workable connections for about 19,000 candidate trips (10,289 remain after the recurrence rule).

**Rejected:** a separate three-flight matching query (two versions of the rules); combining precomputed one-stop results (only the 7 hubs have them, and rates cannot be combined).

## R2. A trip's day

The day is the first flight's service date. From the schedule:

| First connection | Second connection, from the middle flight's day | The day |
|---|---|---|
| End of period | – | End of period (left out) |
| Does not connect | – | Not connecting |
| Connects | End of period, or the middle flight's day is after the period | End of period (left out) |
| Connects | Does not connect | Not connecting |
| Connects | Connects | Connecting |

The recurrence rule uses these, as for one stop: connecting days over the period's days less the end-of-period days, at least 60%.

A connecting day is **paired** unless a flight failed a data-quality check. A paired day **worked** when both connections were feasible.

## R3. Failures

Each paired day that did not work is counted at the first connection that was not feasible (D39). A cancelled or diverted middle flight makes both connections infeasible, so it counts at the first. The days with a cancelled or diverted flight are given as well; they overlap with the two counts and are labelled so.

## R4. Usual times

The most frequent complete schedule (all six times) over the connecting days, ties to the earliest. Layovers and travel time are those of that schedule, so the shown times always agree with each other. Medians taken separately can mix two schedules or break at midnight (specs/008 review round 4).

## R5. Sold minimum

See the table in [spec.md](spec.md) and decision D37.

## R6. Airports

**Decision:** a second list, `GET /v1/two-stop/airports`, in the shape of `GET /v1/airports`.

**Why:** `GET /v1/airports` stays exactly as it is (FR-010). The page refuses an answer with an unknown field, so adding one would break search on pages that were open, or saved offline, before the update.

Airports that only two-stop trips serve are added to the database's airport table for their names.

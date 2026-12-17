# Review: Trips with Two Stops

Each round is a new `feature-reviewer` agent with no prior context.

## Round 1 (2026-12-16): CHANGES REQUIRED

| Finding | Severity | Answer |
|---|---|---|
| A date whose outcome is unknown (missing actual times, or a trip that ends after the data) was reported as "did not connect" | BLOCKING | Fixed: each match says `connected`, `not_counted`, `after_data` or `not_connected`, from two more day masks. Unit, API and component tests. Both reported trips give the right answer on the full data |
| The month table said "no flights" for months in which the flights flew | BLOCKING | Fixed: "no days counted", also in the history line. Component test |
| Failure counts were shown below the minimum sample | SHOULD-FIX | Fixed: below 30 days the details show no outcome. Component test |
| The way back was looked up on the date of the way there; the second connection of an uncovered trip could be a day early | SHOULD-FIX | Fixed: both are looked up without a date, and the button says so (D43). Component tests |
| `serve-search` did not record the sold-routings file in the manifest | NIT | Fixed, with a test |
| No waking message for the two-stop list | NIT | Fixed, with a component test |

The one-stop lookup (feature 007) also reads a day left out for missing times as "did not operate as a connection". FR-010 keeps its answers unchanged here. It will be fixed in `more-data`, which rebuilds those tables; the first day of trips from Guam (round 2) is checked there too.

Found while trying real trips before this round's fixes: a 46-minute layover that worked on 10% of days gave no hint why. The details now give each connection's scheduled and needed time.

## Round 2 (2026-12-16): CHANGES REQUIRED

| Finding | Severity | Answer |
|---|---|---|
| A trip in which two flights share a number could not be looked up: the page read each number once | BLOCKING | Fixed: two or three flights written as a list, or in a link, are taken as written (D44). The number's record shows the legs of both flights. Unit and component tests |
| On the first day of the data, trips from Guam were reported as "did not connect", although their second flight is dated the day before and is not in the data | BLOCKING | Fixed: such a day is unknown, like the last days, and left out of the recurrence rule. The state is now `outside_data`. Unit test across the date line |
| Cards did not say that the arrival is on another day | SHOULD-FIX | Fixed: "+1 day", from a new field `arr_day_offset` that the pipeline computes from each airport's own clock. The browser's formula for one-stop trips assumes less than 12 hours between the two clocks, which is wrong for Guam. Unit and component tests |
| When the airports of two-stop trips could not be loaded, browsing hid those trips silently | SHOULD-FIX | Fixed: a message and Retry; one-stop browsing still works. Component test |
| "0 days with a cancelled flight" | NIT | Fixed: only what occurred is named |
| A month could show a rate inside a trip with insufficient data | NIT | Fixed. Component test |

In the pull request's checks, one of two browser runs of the same commit failed: 21 pixels of rounded corners differed by one step of 255. The screenshot tests now ignore differences that small (D45).

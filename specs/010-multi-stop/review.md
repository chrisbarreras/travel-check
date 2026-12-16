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

The one-stop lookup (feature 007) also reads a day left out for missing times as "did not operate as a connection". FR-010 keeps its answers unchanged here. It will be fixed in `more-data`, which rebuilds those tables.

Found while trying real trips before this round's fixes: a 46-minute layover that worked on 10% of days gave no hint why. The details now give each connection's scheduled and needed time.

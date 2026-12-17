# Review: More Data

Each round is a new `feature-reviewer` agent with no prior context.

## Round 1 (2026-12-17): CHANGES REQUIRED

No wrong rate: the reviewer's own recount of 210 one-stop trips agreed with the database.

| Finding | Severity | Answer |
|---|---|---|
| "A flight's actual times are missing" was shown for every day left out for data quality. On about 96% of those days the times exist but disagree with each other | BLOCKING | Fixed: "a flight's recorded times are missing or inconsistent", for one and two stops, in the methodology and the contracts (D57). Component tests; the synthetic year has such a day too |
| The methodology, ADR-0020, the contract and FR-003 said that the 7 scored hubs choose the examples. The code chooses them from every connecting airport | BLOCKING | Fixed: the texts now say what the code does, also in the report (D56). One comment in `config/phase1.toml` waits for the next rebuild, because its checksum is part of the data version |
| The manifests did not give the period of the T-100 file | BLOCKING | Fixed: the file is named `t100/2025-09_2026-08`, as the other sources are named by month or quarter. A test compares both committed manifests with the configuration |
| No test showed that a changed two-stop minimum takes effect | SHOULD-FIX | Added: the same file of sold routings, built at two minimums. It fails when the old fault is put back |
| The README's run times were several times too short | SHOULD-FIX | Fixed: about 1 hour, then about 6 hours for `serve` |
| The API contract of feature 007 described a removed field | NIT | Fixed: `contracts/api.md` of this feature replaces it; the architecture document names the new table and the fixed test data |

**For the owner:** SC-002 is missed by 2.3%. The cause and the decision to keep the rule are in `validation.md` and D51.

## Round 2 (2026-12-17): CHANGES REQUIRED

No wrong rate and no wrong lookup answer: 500 one-stop trips recounted. Eleven differed by one day, because the reviewer's script counted a cancelled flight on a day that the documented rule leaves out.

| Finding | Severity | Answer |
|---|---|---|
| The report said that trips are built "through a selected hub", from passengers "over the period" | BLOCKING | Fixed, with a test: any connecting airport, and the ticket sample's own quarters |
| The methodology gave old figures for Southwest and the other airlines as current | BLOCKING | Fixed, recounted from the current data. The other sections on the current data were read in full: the average number of legs per flight number (6.4, now 7.2) and the period of the two-stop passengers were outdated too |
| Browsing an uncovered pair blamed "one of the covered hubs" | SHOULD-FIX | Fixed: not sold often enough, or too few days. Component test |
| The contracts did not mention the renamed reason and the removed `analyzed_hubs` | NIT | Fixed in `contracts/api.md`, with a pointer from 008 |
| The command contract did not describe the two builds | NIT | Fixed |
| Two request-limit tests used the old number of routes and trips | NIT | Fixed: read from `api/data.lock.json` |

After round 1 only the quoted sentences had been corrected. This time every document, comment and page text was searched for the old hub wording, periods and figures.

**For the owner:** the LaGuardia disruption note's FAA page was checked only through a search engine's quotation, as `config/disruption_notes.toml` says. Open it once to confirm.

## Round 3 (2026-12-17): CHANGES REQUIRED

Every rate, count and day compared with the reviewer's own recount agreed (653 one-stop and 250 two-stop trips).

| Finding | Severity | Answer |
|---|---|---|
| For the 3 trips from Guam, a lookup by date took the wrong day for the second flight, so a day could read "not scheduled" when it was | BLOCKING | Fixed (D58): the stored day is now −1. An independent check over all 195,364 trips found exactly these 3 before and none after. The reported lookups give the right state. The database was published again; only these 3 values changed. Unit and API tests |
| A link with the same unknown number twice gave its message twice | NIT | Fixed, with a component test |

Found while fixing it: the "+1 day" beside arrival times had the same fault on the site, for the 6 trips that touch Guam. Fixed, with unit tests.

## Round 4 (2026-12-17): CHANGES REQUIRED

No wrong rate, count or stored day: 618 one-stop trips recounted, and the day of the second flight checked on all 182,143 connecting days.

| Finding | Severity | Answer |
|---|---|---|
| For a date on which the asked numbers were on no covered trip's flights, the page said that the flights "were not scheduled to connect". Some had connected, at other times | BLOCKING | Fixed (D59): it now says that this is not known. The firm sentence stays only when the numbers were on a covered trip's flights that day. Component and API tests, for one and two stops |
| The README said that the current build uses "the same data" as Phase 0, with a command that fails on a fresh copy. Two quickstarts had the old period or command | BLOCKING | Fixed in all three: the current periods, and `run` with its download |

Checked against the flight records with 18,000 random lookups by date: 56 answers with the firm sentence, none contradicted; 3,009 answers "not known", of which 145 had really connected.

## Round 5 (2026-12-17): CHANGES REQUIRED

No wrong number: 2,504 one-stop and 1,200 two-stop trips recounted, and 1,390 dated answers with the firm sentence, none contradicted.

| Finding | Severity | Answer |
|---|---|---|
| "No connection there is covered" was shown at airports where covered two-stop trips connect | BLOCKING | Fixed (D60): it speaks of one-stop itineraries. The same gap was in the "not sold" reason, two messages for a date, the browse text and the two route messages: all limited the same way. API and component tests with two pairs from a covered two-stop trip |
| The quickstart of feature 007 expected the old row counts | NIT | Fixed, there and in 010: they point to `api/data.lock.json` |
| The README's Phase 0 commands need the tag `phase0-final` | NIT | Fixed, there and in the 001 quickstart |

## Round 6 (2026-12-17): CHANGES REQUIRED

No wrong rate, count or stored day: 1,998 one-stop trips recounted.

| Finding | Severity | Answer |
|---|---|---|
| Browsing with a date said "Only itineraries that connected that day are shown". The list also holds cancelled flights and missed connections | BLOCKING | Fixed: "scheduled to connect that day, and whose day is counted", and that the outcome is not shown. Every page text with "connected" was read again |
| "These flights were not scheduled to connect" was still false when the numbers also flew other legs that day | BLOCKING | Fixed (D59, revised): no text speaks for the asked flights any more, only for the covered trip, also on its card. The order shown is always named |
| With a date, the trip flown that day in the other order was missed | SHOULD-FIX | Fixed (D61), for two and three flights. API tests with numbers reused in reverse |
| An old period in a contract, and a comment without its type | NIT | Fixed |

The round 4 check had asked only in the order flown, and so missed the reversed cases. The new check compares with the scheduled times of the flights, in both orders: 16,000 dated lookups on 8 days. All 9,357 with a covered connection under those numbers found it, and none of the 6,643 others claimed one.

## Round 7 (2026-12-17): CHANGES REQUIRED

No wrong rate or stored day: 903 one-stop trips recounted.

| Finding | Severity | Answer |
|---|---|---|
| A search for one number judged a trip by its first flight only, also on days on which the number flew the second. Trips were left out, and some were denied | BLOCKING | Fixed: the flight it flew that day counts; without a date, the one it flew more often. The five reported searches give the right trips. API test with a number that moves |
| "Itineraries that use either flight" had the same fault between the two numbers | SHOULD-FIX | Fixed with the same rule. API test in both orders |

After three rounds with a further kind of dated search each, all kinds were compared with the scheduled flights by separate code, on 8 days:

- **One number** (12,000 searches): the trips, their count and the outcome always agree. One state differed, and there the service was right.
- **Either flight** (262,934 cards): none wrong.
- **Two numbers, both orders** (16,000): none wrong.
- **Three numbers, any order** (8,857 trips flown that day): all found.

The one difference led to a limit that is now stated in the methodology (D62): 6 trips whose first flight left at 23:59 on some days and after midnight on others.

## Round 8 (2026-12-17): APPROVE

3,466 one-stop and 1,500 two-stop trips recounted, 6,400 dated searches and 68,624 cards compared with the schedule: no difference.

| Finding | Severity | Answer |
|---|---|---|
| For a day without a connection, a list cut to 50 did not say so | SHOULD-FIX | Fixed, with a component test |
| The page advised adding a date when one was given | NIT | Fixed |
| The database's version history stopped at 1.3.0 | NIT | Fixed |

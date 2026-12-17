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

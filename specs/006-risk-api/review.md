# Independent review: Risk API

Each round is a new `feature-reviewer` agent, given only `specs/006-risk-api` and the base branch `main` (constitution, Development Workflow).

## Round 1 (main...1d5e196)

**Verdict:** CHANGES REQUIRED. 2 blocking, 9 should-fix, 4 nits.

**Checks the reviewer ran:**
- **API:** 98 tests; ruff, pyright and the OpenAPI check all pass.
- **Pipeline:** ruff, pyright, `schemas --check` and 118 targeted tests pass. The whole pipeline suite did not finish while the full-data run competed for the machine. It later passed separately: 597 tests.
- **Web:** format, lint, types, 1,147 unit and component tests, build and size all pass.
- **Browser tests in Docker:** 5 timeouts under load. They passed on rerun, so the result is inconclusive.

### Findings and responses

| # | Severity | Finding | Response |
|---|---|---|---|
| 1 | BLOCKING | Showcase routes' API documents list every itinerary (63 on LGA-LAX), not the file's 12. The extra itineraries could not be opened, and the spec and contract still said "identical to the file" | Fixed by keeping the subset rule and making it reachable. A showcase route shows its file at once. When the API answers with the same data version and a document that agrees with every shown itinerary, the explorer adds the itineraries the file leaves out (`getFullRoute`). `check_showcase_route` now also checks comparisons and disruption notes. The fixture's LIT-LGA document has one itinerary more than its file, so the tests exercise the real case. FR-004, FR-016, SC-002, US1 scenarios 4–5, US3 scenario 4, contract Guarantee 1 and the data-access contract are amended (T047) |
| 2 | BLOCKING | `api-checks` was not a required check | Added to ruleset 28267343. The required checks are now `checks`, `web-checks`, `web-browser`, `web-lighthouse` and `api-checks`. Recorded in FR-022 and `docs/architecture.md` (T048) |
| 3 | SHOULD-FIX | The rate limit trusted the client-sent first `X-Forwarded-For` entry | Fixed: the limit keys on the last entry, which the host's proxy appends. uvicorn runs with `--no-proxy-headers`. A test sends a new first entry per request and gets 429 after the limit (T049) |
| 4 | SHOULD-FIX | `transfer=²` gave 500 and Arabic-Indic digits were accepted | Fixed: one to three ASCII digits only. Both cases, and `0030`, are in `test_bad_transfer_is_400` (T050) |
| 5 | SHOULD-FIX | The image with the data was pushed before its visibility was checked | Fixed: a data-free placeholder is pushed first and the package must be private before the real image is pushed (T051) |
| 6 | SHOULD-FIX | The smoke check could pass against the previous deploy | Fixed: `/v1/health` reports `image_commit` (build argument `GIT_COMMIT`), and the smoke check waits for `github.sha` (T052) |
| 7 | SHOULD-FIX | The data version did not identify the build's code | Fixed: `DataVersion.git_commit` is the commit the showcase files were published at. `serve` refuses to build when the pipeline code, its lock or the configuration changed since then (`build_inputs_changed`). The explorer compares all four fields (T053) |
| 8 | SHOULD-FIX | The waking message appeared only after 8 s | Fixed: it appears after 1 s without an answer, once. Unit, e2e and axe tests check it at 1 s (T054) |
| 9 | SHOULD-FIX | Lower-case and malformed addresses opened the default example | Fixed: the route is upper-cased. A malformed route is kept and told plainly that it is not covered, under the heading "Route not recognized", with "Back to the example" (T055) |
| 10 | SHOULD-FIX | The cross-check covered 13 routes; SC-003 needs at least 20 | Fixed: seven more synthetic routes (all cancelled, diverted days, one day, all feasible, tight, a long series near the threshold, mixed). 20 routes, 770 cases, reproduced by the browser (T056) |
| 11 | SHOULD-FIX | The new UI states had no screenshots, and "unavailable" had no axe check | Fixed: screenshots of reverse, unavailable and not covered at 360 and 1280 px, and an axe check of unavailable. The screenshots also showed an unstyled Retry button, which now has a 44 px target (T057) |
| 12 | NIT | The startup check cannot repeat the showcase comparison | data-model.md corrected: the `serve` stage makes that comparison, since the committed files are not in the image |
| 13 | NIT | `gzip;q=0`, and one ETag for both representations | Fixed: `accepts_gzip` honors q=0, and the gzip representation's ETag ends in `-gz` |
| 14 | NIT | tasks.md out of step | T043 ticked; the test file names as built are listed |
| 15 | NIT | `[serve] batch_origins` is part of the data version | Accepted. The data version is the whole configuration's checksum, as in Phase 1. A batch-size change is rare, and republishing the static files with it is cheap |

Unverified in round 1 because their tasks were open: FR-003, SC-004 and SC-006 on the full data (T018, T042), and SC-008 (T046, which needs the owner's accounts). They are recorded in validation.md.

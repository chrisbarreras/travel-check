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

## Round 2 (main...d489f1c)

**Verdict:** CHANGES REQUIRED. 2 blocking, 2 should-fix, 3 nits.

**Checks the reviewer ran:**
- **API:** 103 of 104 tests pass. The one failure was the stale fixture export (finding 1). Lint, types and OpenAPI pass.
- **Pipeline:** lint, types and `schemas --check` pass; 126 targeted tests pass.
- **Web:** format, lint, types, 1,192 unit and component tests, build and size pass.
- **Browser:** 7 tests failed, locally and in CI, all from finding 1.

### Findings and responses

| # | Severity | Finding | Response |
|---|---|---|---|
| 1 | BLOCKING | d489f1c republished the manifest at a new commit without regenerating the API fixtures, so every fixture route was refused as `version_mismatch` and 7 browser tests and `api-checks` failed | Fixed: the fixtures and the expectations file were regenerated. A new unit test checks that every exported fixture route carries the committed manifest's data version, so the fast suite catches this before the browser tests do |
| 2 | BLOCKING | An itinerary only the API's list has could not be opened by address: the file's list was checked first, and the selection fell back | Fixed: `RouteState.fuller` marks a showcase route whose full list may still arrive. The explorer does not resolve a linked itinerary missing from the file until that list has settled, and falls back only if it is still missing or the service fails. A component test and an e2e test open `LIT-ATL-LGA:SYNTHETIC-EXTRA` by address, and a component test checks the fallback when the service fails |
| 3 | SHOULD-FIX | The itinerary endpoint allowed reading every itinerary in about 20 hours (SC-007) | Fixed: itinerary and rate requests have an hourly cap of 3,000 on top of 120 a minute, so 146,444 itineraries take one client over 48 hours. Tested by simulation. The explorer never calls these endpoints, because the slider computes in the browser |
| 4 | SHOULD-FIX | The serve manifest lacked input checksums (FR-003) | Fixed: `serve_manifest.json` records the sha256 of every derived file the stage reads (`SERVE_INPUTS`) and the pinned source files from the showcase manifest. Asserted in the stage test |
| 5 | NIT | `validate_database` still compared whole showcase files | Fixed: the rule now lives in one place, `serve.showcase_problems`, which the stage and `validate_database` both use. A test checks that a wider document validates |
| 6 | NIT | Docs disagreed with the code | Fixed: research R4 and R7, the data-model `meta` row, ADR-0017 and the methodology now name the commit and the last `X-Forwarded-For` entry. validation.md is written with the full-data run (T018, T044) |
| 7 | NIT | "Unavailable" said the service did not answer | Reworded: "The data service could not provide this route right now." Screenshots updated |

Not verified by either round: whether Render's proxy appends the client address last. That is checked once the service exists (T046). If it is not, the limit falls back to visitors sharing buckets, which is safe.

## Round 3 (main...8fe40e2)

**Verdict:** CHANGES REQUIRED. 2 blocking, both failing CI checks; the code itself had no blocking defect. Also 1 should-fix and 4 nits.

**Checks the reviewer ran:**
- **API:** 105 tests; lint, types and OpenAPI pass.
- **Pipeline:** lint, types and schemas pass; 145 unit and 7 integration tests pass.
- **Web:** format, lint, types and 1,195 tests pass.
- **CI:** `api` and `web-lighthouse` pass. `web-browser` (one screenshot) and the pipeline `checks` job failed.

### Findings and responses

| # | Severity | Finding | Response |
|---|---|---|---|
| 1 | BLOCKING | `test_build_inputs_changed_compares_with_git` needed the repository's full history, so it failed in CI's shallow checkout | Fixed: the test builds a throwaway repository in `tmp_path` with commits that change only a non-input file, then pipeline code |
| 2 | BLOCKING | The "not covered" screenshot at 1280 px differed in CI by one pixel row in the route picker | Fixed: the test waits until the picker shows the address's route, then for two animation frames, before capturing. The references were regenerated in the pinned image and the whole browser suite was rerun there |
| 3 | SHOULD-FIX | The release tag left out the commit, and the upload replaced assets in place | Fixed: the tag includes `git_commit[:12]`, and `publish_data.py` never replaces an existing database (no `--clobber`). It stops when the tag already holds a different one |
| 4 | NIT | The contract gave a three-part `X-Data-Version` | Fixed: four parts, with the commit |
| 5 | NIT | HEAD responses said `Content-Length: 0` | Fixed: HEAD keeps the length a GET would send; tested |
| 6 | NIT | A route id with a trailing newline passed the format check | Fixed: `fullmatch`; `LIT-LGA%0A` is a 400 in the tests |
| 7 | NIT | The methodology described the cross-check's coverage out of date | Fixed: 20 routes at 15, 30, 45, 60 and 90 minutes |

## Round 4 (main...ed69bc5)

**Verdict:** CHANGES REQUIRED. 1 blocking (the full-data evidence was not yet produced), 4 should-fix, 3 nits. The reviewer found no code defects.

**Checks the reviewer ran:**
- **API:** 106 tests; lint, types and OpenAPI pass.
- **Pipeline:** lint, types and schemas pass; 579 tests pass.
- **Web:** format, lint, types, 1,195 tests, build and size pass.
- **CI at ed69bc5:** all green.

### Findings and responses

| # | Severity | Finding | Response |
|---|---|---|---|
| 1 | BLOCKING | The full-data evidence (FR-003, SC-004, SC-006) and the lock were missing | Produced: `serve` and `serve --check` on the full data (same content digest), the benchmark over all 24,297 routes (95th percentile 9.2 ms), validation.md, and `api/data.lock.json` committed |
| 2 | SHOULD-FIX | Without an API, covered routes were called "not covered in the data period" | Fixed: a `no_service` result shows "Only the example routes are available here". "Not covered" is kept for the API's 404 and malformed ids |
| 3 | SHOULD-FIX | Nothing tied the lock's version to the published manifest | Fixed: `api/tests/test_lock.py` fails when they name different builds, so `api-checks` blocks a merge that would make every route "unavailable" |
| 4 | SHOULD-FIX | The API's DuckDB connection did not limit threads, so the benchmark was not a one-core figure | Fixed: the store opens DuckDB with one thread (tested). The benchmark ran after this fix |
| 5 | SHOULD-FIX | The stage was only tested in one batch | Fixed: one origin per batch gives identical documents and airports. The run also found that `serve --check` overwrote the real manifest, which is now fixed and tested |
| 6 | NIT | `build_inputs_changed` ignores untracked files | Deferred: the fix changes pipeline code, which would force another republish and full rebuild. Recorded in the roadmap's backlog for the next data rebuild. Tracked files are what CI and reviews see |
| 7 | NIT | The transfer range is a constant | A test now asserts it equals `itineraries.max_layover_min` |
| 8 | NIT | The attempt timeout did not cover reading the body | Fixed: the body is read inside the same time limit; a stalled-body test shows "unavailable" |

## Round 5 (main...b0b1178)

**Verdict:** CHANGES REQUIRED. 1 blocking, 1 should-fix, 6 nits. The reviewer found no defects in the API, explorer or serve stage that give a wrong result. Every automated check passed:
- **API:** 108 tests.
- **Pipeline:** 601 tests.
- **Web:** 1,196 tests, size budgets, and CI's browser and Lighthouse jobs.

The reviewer also re-checked the full-data lock, the data version and a 2,000-route benchmark (95th percentile 8.5 ms). They validated all 24,297 documents with the contract's rules: 0 problems in 93 s.

### Findings and responses

| # | Severity | Finding | Response |
|---|---|---|---|
| 1 | BLOCKING | `reports/phase1/manifest.json` still named the configuration from before the `[serve]` and `[airports]` tables, so `flight-pipeline verify` would fail | Fixed: `flight-pipeline report` rerun. Only the manifest changed: the summaries are identical. Its runtime fields are now null, because this was a report-only run. A unit test checks that both committed Phase 1 manifests name the committed configuration's checksum |
| 2 | SHOULD-FIX | The stage validated only the showcase documents with the contract's sample rules | Fixed: `stage_serve` validates every document with `validation_context(cfg)`, about 90 s on the full data. data-model.md updated. On the committed database, the reviewer's full validation found 0 problems |
| 3 | NIT | Wording from before rounds 1 and 4 (workflow comment, `routed.ts`, README `run`, research R9) | Fixed |
| 4 | NIT | The smoke check's documented wait (3 min) differed from the code (10 min) | Docs aligned with the code: the wait covers the new image starting |
| 5 | NIT | The production image allowed localhost origins | Fixed: the image sets `TRAVELCHECK_ORIGINS=https://chrisbarreras.github.io` |
| 6 | NIT | "Only the example routes" had no axe or visual check | Added: axe at 360 and 1280 px, and screenshots at both widths |
| 7 | NIT | Widening a showcase route did not compare comparisons and notes | Fixed: it widens only when the comparisons are equal and every shown note is kept |
| 8 | NIT | The limit arithmetic ignores in-memory buckets reset by sleep | Noted in research R7: SC-007 still holds, at about 24.3 hours, and a persisted start would widen the margin if spin-down rules change |

## Round 6 (main...5ecb61f)

**Verdict:** CHANGES REQUIRED. 1 blocking, 1 should-fix. The reviewer found no defect in the API, the serve stage or the explorer that gives a wrong number.

**Checks the reviewer ran:**
- **API:** 108 tests.
- **Pipeline:** 602 tests.
- **Web:** 1,196 tests and the size budgets.
- **CI:** `web-browser` and `web-lighthouse` green at 5ecb61f; `api` failed on lint (finding 1).

### Findings and responses

| # | Severity | Finding | Response |
|---|---|---|---|
| 1 | BLOCKING | `api-checks` failed lint: round 5 left a docstring line in `smoke.py` over 100 characters | Fixed in 589ba30 (wrapped). The whole `api` workflow, with the image build and probe, is green again |
| 2 | SHOULD-FIX | `run` counted the 90-minute serve stage against Phase 1's 30-minute runtime limit (specs/002 SC-008) | Fixed: `run` measures and records the Phase 1 runtime before `serve`, whose duration stays in its own manifest. The runtime test makes `serve` look an hour slow and still sees `runtime_exceeded: false` |

## Round 7 (main...076f800)

**Verdict:** APPROVE. No blocking findings; 2 should-fix, 3 nits.

**Checks the reviewer ran, all passing:**
- **API:** 108 tests, OpenAPI and expectations up to date.
- **Pipeline:** 602 tests, schemas up to date.
- **Web:** 1,196 tests and the size budgets.
- **CI at 076f800:** every job green.
- **Ruleset:** requires `api-checks`.
- **SC-007 re-check:** over the full database's route counts, about 39.5 hours to read every route document.

### Findings and responses

| # | Severity | Finding | Response |
|---|---|---|---|
| 1 | SHOULD-FIX | Route documents cached for an hour could keep a visitor on "unavailable" for up to an hour after both sides were updated, and Retry would not help | Fixed: the explorer fetches with `cache: "no-cache"`, so the browser revalidates and a new build is seen at once. Unit-tested |
| 2 | SHOULD-FIX | `publish_data.py` did not check that the data repository is private | Fixed: it refuses to upload unless `gh repo view --json visibility` says `PRIVATE`. Unit-tested |
| 3 | NIT | The waking live region was mounted with its text already in it | Fixed: `WakingStatus` keeps an empty `role="status"` region on the page and fills it when waking. Two e2e tests now select statuses by their text |
| 4 | NIT | FR-019's wording predated research R5's revision | Revised |
| 5 | NIT | `accepts_gzip` gave up at `*;q=0` before an explicit `gzip`, and compared `q` case-sensitively | Fixed: an explicit `gzip` decides, else `*`; parameter names are compared case-insensitively. Tested |

This round approves the feature. These responses change the explorer's fetch, one script and a test helper. They do not change the API's answers or the data.

# Tasks: Risk API

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Required (constitution II). Calculation, pipeline and schema code are test-first: write the failing test, then the code.

## Format: `[ID] [P?] [Story] Description`

---

## Phase 1: Setup

- [X] T001 Create the uv project `api/` (`api/pyproject.toml`: package `travelcheck-api`, Python 3.13, path dependency on `../pipeline`, `fastapi` and `uvicorn` pinned via `[tool.uv] exclude-newer` 14 days back; dev group `pytest`, `httpx`, `ruff`, `pyright`, `jsonschema`), with `api/src/travelcheck_api/__init__.py`, `api/uv.lock`, and ruff and pyright settings matching `pipeline/pyproject.toml`
- [X] T002 [P] Add the API models to the generated contract: `flight_pipeline/schemas.py` includes `api_models.PUBLISHED_API_MODELS` in `json_schema()`, so `flight-pipeline schemas` writes their types into `shared/types/showcase.ts` (research R5, revised: `openapi-typescript` declares a TypeScript 5 peer); test in `pipeline/tests/unit/test_schemas.py`
- [X] T003 [P] Add the `[serve]` table (`batch_origins = 8`, `max_database_mb = 1024`; the database is always `<derived_dir>/api/travelcheck.duckdb`) to `config/phase1.toml` and its typed section with validation to `pipeline/src/flight_pipeline/config.py`, per data-model.md "Configuration additions" (test first in `pipeline/tests/test_config.py`)

---

## Phase 2: Foundational

**Blocks every story.**

- [X] T004 Write failing model tests in `pipeline/tests/test_api_models.py`: every rule in data-model.md for `DataVersion.config_sha256`, `DataVersion.notes_sha256`, `CoveredRoute.route_id`, `CoveredRoute.origin`, `CoveredRoute.dest`, `CoveredRoute.itinerary_count`, `RouteList.routes` (sorted, unique), `ApiRoute.airports` (exactly the route's airports, sorted), `TransferRate.transfer_min`, `TransferRate.count_feasible`, `TransferRate.status`, `TransferRate.rate` (null exactly when insufficient), `ApiError.error`, `ApiError.reverse_route_id`, `ApiError.retry_after_s`
- [X] T005 Implement `pipeline/src/flight_pipeline/api_models.py` (DataVersion, Health, CoveredRoute, RouteList, ApiRoute, ApiItinerary, TransferRate, ApiError) to the rules of data-model.md for the fields cited in T004, reusing `RouteFile`, `ShowcaseItinerary`, `DataPeriod`, `AirportInfo` unchanged
- [X] T006 Write failing tests, then implement `pipeline/src/flight_pipeline/serve.py` writer and reader: `write_database(path, meta, airports, documents)` storing `routes.document_gz` as gzip (mtime 0) of `stable_bytes(RouteFile)` per data-model.md `routes` table, and `validate_database(path, showcase_dir)` with every check listed under "Validation"; tests in `pipeline/tests/unit/test_serve_db.py` on a database built from the committed showcase files (byte equality with the committed files; determinism: two writes give the same *content digest*, because a DuckDB file's own bytes are not guaranteed to repeat)
- [X] T007 Build the API fixture: `api/tests/fixtures/build_fixture.py` writes the test database with the pipeline's `DatabaseWriter` from `site-data/showcase/routes/*.json` plus a synthetic non-showcase route LIT-BOS (one itinerary with enough days, one with too few); reverse-direction cases come from the showcase routes (for example LAX-LGA). The tests build it once per session (about 1 s), so no binary is committed; a test checks that a rebuild has the same content digest
- [X] T008 Implement `api/src/travelcheck_api/settings.py` (database path `TRAVELCHECK_DB`, allowed origins, limits from environment with the contract's defaults) and `api/src/travelcheck_api/store.py` (read-only DuckDB connection with `memory_limit` 256 MB, `meta`, route lookup, startup validation of the 12 showcase routes and the largest route), test first in `api/tests/test_store.py`
- [X] T009 Create the app skeleton `api/src/travelcheck_api/app.py` with `/v1/health` (200 `Health`, 503 `starting`), the `X-Data-Version` header, `ApiError` handlers for 400/404/405/429/503, test first in `api/tests/test_health.py`
- [X] T010 [P] Implement `api/scripts/openapi.py` (write or `--check` `shared/schemas/api.openapi.json` from the app without a server) and run `flight-pipeline schemas` to regenerate the contract; test that `--check` fails on a changed model (`api/tests/test_openapi.py`)
- [X] T011 [P] Create `.github/workflows/api.yml` job `api-checks` on every push and pull request: `uv sync --locked`, ruff check and format, pyright, pytest and `scripts/openapi.py --check` (the TypeScript types stay checked by the pipeline job's `schemas --check`)
- [X] T012 [P] Write `docs/adr/0017-static-plus-api.md` (static files and API both; precompute every value; Render free tier first; private derived data and private image; extends ADR-0001 and ADR-0003; settles ADR-0002's "container host chosen in Phase 2") and link it from `docs/adr/README.md`

**Checkpoint**: models, contract generation, database format, fixture and an API that reports health.

---

## Phase 3: User Story 2 - Results for every built itinerary, measured and reproducible (P1)

**Goal**: the pipeline produces the API database for every itinerary. **Independent test**: run `serve` on the pipeline fixtures and on the full data; every itinerary has a document; measurements recorded; `--check` matches.

- [X] T013 [US2] Write failing tests in `pipeline/tests/test_serve.py` for `plan_batches(origins, batch_origins)` (stable, covers every origin once) and for `stage_serve` on the existing end-to-end pipeline fixtures: every built itinerary appears in exactly one route document; insufficient-data itineraries keep counts and no rate; documents validate as `RouteFile`; non-showcase routes have empty `comparisons`
- [X] T014 [US2] Implement `stage_serve` in `pipeline/src/flight_pipeline/stages.py` with helpers in `serve.py`: per batch of origins, rebuild daily matching with `build_itineraries(..., od_pairs=...)` and check equality with the full build (as `_write_itinerary_days` does), classify at the default scenario, `build_insights` (parallel intervals), `assemble.showcase_itinerary` per itinerary, write documents; take showcase routes' `comparisons` from the published files; collect airports from `providers/airports.py`
- [X] T015 [US2] Add measurements and manifest: `meta.measurements` (itineraries, routes, connecting days, largest route id and bytes, total `document_bytes`, database bytes, duration, peak batch rows) and `data/derived/phase1/serve_manifest.json` with `database_sha256`; fail above `max_database_mb`; test in `pipeline/tests/test_serve.py`
- [X] T016 [US2] Add the `serve` command with `--check` (rebuild to a temporary file and compare sha256) to `pipeline/src/flight_pipeline/cli.py`; append `serve` to `cmd_run`; test in `pipeline/tests/test_cli.py`
- [X] T017 [US2] Assert FR-004 in the stage: every itinerary a committed showcase file publishes must be byte-identical in the route's document (which lists every itinerary of the route, not only the file's 12), and the curated comparisons equal; the stage fails otherwise (`check_showcase_route`); tested on the synthetic run and with a tampered file (`test_serve_db.py`)
- [X] T018 [US2] Run `flight-pipeline serve` on the full data, then `serve --check`; record itineraries, routes, sizes, largest route and duration in `specs/006-risk-api/validation.md`; write `api/data.lock.json` (sha256, bytes, data version, measurements; `release_tag` left empty until upload)

**Checkpoint**: the full database exists, is measured and reproducible.

---

## Phase 4: User Story 1 - Open any covered route by its address (P1)

**Goal**: API route endpoints and the explorer reading them. **Independent test**: explorer at a non-showcase route against the fixture-backed API (request routing), every number matching the document.

- [X] T019 [US1] Write failing tests in `api/tests/test_routes.py` per contracts/api.md: `/v1/routes` (identities only, sorted), `/v1/routes/{id}` (200 `ApiRoute`, gzip and plain, ETag and Cache-Control, upper-casing), 400 malformed and origin = dest, 404 `not_covered` with the period, 404 `reverse_covered` with `reverse_route_id`, itinerary 200 and 404 `not_found`; showcase routes' `route` bytes equal the committed files (SC-002)
- [X] T020 [US1] Implement the route, route-list and itinerary endpoints in `api/src/travelcheck_api/app.py` using `store.py`, returning stored gzip bytes directly when accepted
- [X] T021 [US1] [P] Write `api/tests/test_contract.py`: every response of every endpoint over the fixture validates against `shared/schemas/api.openapi.json` components
- [X] T022 [US1] Write failing tests, then implement `isRouteId` in `web/src/data/route.ts` and change `web/src/selection/url.ts` to keep any well-formed route id (no silent replacement by the landing route), tests in `web/tests/unit/url.test.ts`
- [X] T023 [US1] Write failing tests, then implement `web/src/data/api.ts` `apiSource(apiBase, fetchImpl, clock)` for the ready path: fetch `ApiRoute`, validate with a generated Ajv validator for `ApiRoute` (add to `web/src/data/validate.ts` generation), check `data_version` against the static `manifest.json` (`version_mismatch`), map 404 bodies to `not_covered` and `reverse_covered`; tests in `web/tests/unit/api-source.test.ts`
- [X] T024 [US1] Implement `web/src/data/routed.ts` `routedSource` and the `RouteLoad` type in `web/src/data/types.ts` per contracts/data-access.md; showcase ids from static only; unset `VITE_API_BASE` gives `not_covered` for others; wire it in `web/src/data/context.tsx`; tests in `web/tests/unit/routed-source.test.ts`
- [X] T025 [US1] Make the explorer use the route load's airports: `web/src/explorer/Explorer.tsx`, `web/src/data/route.ts` labels and `MapPanel` take airports from `RouteLoad.ready` merged with `index.airports`; render `not_covered` and `reverse_covered` messages in a new `web/src/explorer/RouteStatus.tsx`; component tests in `web/tests/component/route-status.test.tsx`
- [X] T026 [US1] Browser test `web/tests/e2e/api-route.spec.ts`: Playwright request routing serves fixture `ApiRoute` JSON (exported by `api/tests/fixtures/export_json.py` into `web/tests/fixtures/api/`); a non-showcase route shows every itinerary with the same views, slider and panels, numbers checked against the document; not-covered and reverse-covered addresses show their messages

**Checkpoint**: any covered route opens by address against the API.

---

## Phase 5: User Story 4 - Recompute a rate for any transfer time (P2)

**Goal**: the rate endpoint with the shared rule. **Independent test**: shared cases pass in the API; cross-check file matches browser and service.

- [X] T027 [US4] Write failing tests in `api/tests/test_rate.py`: every case of `shared/test-cases/slack-feasibility.json` through the endpoint's calculation; 200 `TransferRate` per data-model.md (`TransferRate.transfer_min`, `TransferRate.status`, `TransferRate.rate`); 400 for missing, non-integer and out-of-range `transfer`
- [X] T028 [US4] Implement the rate endpoint in `api/src/travelcheck_api/app.py` with `flight_pipeline.showcase.slider.recompute` over the itinerary's `daily` series
- [X] T029 [US4] Generate `shared/test-cases/transfer-expectations.json` (`api/scripts/expectations.py`): for every fixture itinerary at transfer times 15, 30, 45, 60 and 90, the rate and counts from `recompute`; an API-side test checks the file is current (`api/tests/test_expectations.py`), and `web/tests/unit/transfer-expectations.test.ts` checks `slackRate` gives the same values (SC-003)

---

## Phase 6: User Story 3 - The explorer keeps working while the service sleeps or fails (P2)

**Goal**: waking, unavailable and version-mismatch states. **Independent test**: browser tests with the API unreachable, slow and failing.

- [X] T030 [US3] Write failing tests, then add the waking logic to `web/src/data/api.ts`: 8 s first timeout, `waking` state, retry every 5 s, `unavailable` after 90 s or on 5xx or 429 or invalid data; injected clock; tests in `web/tests/unit/api-source.test.ts`
- [X] T031 [US3] Render `waking` and `unavailable` in `web/src/explorer/RouteStatus.tsx` (polite live region, Retry button, "Back to the example"); the route appears without reload when ready; component tests in `web/tests/component/route-status.test.tsx`
- [X] T032 [US3] Browser tests `web/tests/e2e/api-waking.spec.ts` with request routing and Playwright's clock: unreachable API keeps showcase routes instant and unchanged; slow API shows waking then the route; 503, 429 and version mismatch show unavailable; no number is shown in any non-ready state
- [X] T033 [US3] [P] Accessibility and keyboard: extend `web/tests/a11y/axe.spec.ts` and `web/tests/keyboard/keyboard.spec.ts` to a non-showcase route and to each status message at desktop and 360 px widths
- [X] T034 [US3] Confirm the web budgets still hold (`npm run build && npm run size`, Lighthouse unchanged); adjust `web/.size-limit` only if the new source exceeds its line, with the reason recorded in `validation.md`

---

## Phase 7: User Story 5 - Deployed, checked and typed end to end (P3)

**Goal**: rate limit, CORS, image, deploy job and smoke. **Independent test**: CI fails on stale types; deploy job gated on secrets runs build, push, hook and smoke.

- [X] T035 [US5] Write failing tests, then implement `api/src/travelcheck_api/limits.py` (token bucket per client from `X-Forwarded-For`'s first address or the socket address; route documents 30 a minute and 600 an hour, other endpoints 120 a minute; 429 with `Retry-After` and `ApiError.retry_after_s` per data-model.md) and wire it as middleware; tests in `api/tests/test_limits.py` with an injected clock, including SC-007's arithmetic (24,297 routes at 600 an hour take over 24 hours)
- [X] T036 [US5] [P] CORS and methods: allowed origins only, `GET` and `HEAD`, 405 otherwise; tests in `api/tests/test_cors.py`
- [X] T037 [US5] Write `api/Dockerfile` (python:3.13-slim, uv-installed locked dependencies, non-root user, database copied from the build context, `uvicorn travelcheck_api.app:app --host 0.0.0.0 --port $PORT`, one worker) and `api/.dockerignore`; the `api-checks` job builds the image with the fixture database and runs `/v1/health` against it
- [X] T038 [US5] Write `api/scripts/smoke.py` (health, one showcase and one non-showcase route, expected data version from `api/data.lock.json`, response times printed; retries while the service wakes and the new image starts, up to 10 minutes) with tests against the fixture app in `api/tests/test_smoke.py`
- [X] T039 [US5] Add the `api-deploy` job to `.github/workflows/api.yml`: on push to `main` after `api-checks`; skipped with a notice unless `DATA_REPO_TOKEN` and `RENDER_DEPLOY_HOOK` exist; download the release asset named in `api/data.lock.json` from `chrisbarreras/travel-check-data`, verify sha256, build and push `ghcr.io/chrisbarreras/travel-check-api` (private) tagged with the commit and `latest`, call the deploy hook, wait for the new data version on `/v1/health`, run `smoke.py`
- [X] T040 [US5] Pass `VITE_API_BASE` from the Actions variable `API_BASE` into the web build in `.github/workflows/web.yml` (unset means static-only, as today)
- [X] T041 [US5] Write `api/scripts/publish_data.py` (Python rather than PowerShell, so it runs anywhere: create or reuse the release for the data version in the private repository with `gh`, upload the database, write `api/data.lock.json` with its `release_tag`; `--lock-only` writes the lock without uploading)

---

## Phase 8: Polish and cross-cutting

- [X] T042 Write `api/scripts/benchmark.py` and run it on the full database with one thread; record 95th percentile and maximum latency for every route in `validation.md` (SC-004: 95th percentile ≤ 100 ms locally per research R11)
- [X] T043 [P] Docs: `docs/methodology.md` (coverage of every built itinerary; precomputation; transfer-time rate on request), `docs/architecture.md` (API, data flow, private data, fallback), `README.md` (run the API; Phase 2 status), `docs/roadmap.md` (risk-api status; revise the Phase 2 exit criterion "no static JSON left" to "the explorer reads every non-showcase route from the API; the static files stay as data format and fallback")
- [X] T044 Run the full suites (pipeline, api, web unit, component, browser in Docker, Lighthouse) and record results in `specs/006-risk-api/validation.md`
- [X] T045 Independent review: `feature-reviewer` on `specs/006-risk-api` against `main`, report saved to `specs/006-risk-api/review.md`; fix BLOCKING and SHOULD-FIX findings; new reviewer rounds until APPROVE
- [ ] T046 Owner setup and first deploy (blocked on the owner's accounts, quickstart.md section 6): upload the database, add the secrets and the variable, confirm the deploy job's smoke check passes, record the live response times in `validation.md`

---

## Dependencies

- Setup → Foundational → stories.
- US2 (database) before US1's full-data checks; US1 can develop against the fixture (T007) in parallel with US2.
- US4 needs US1's itinerary endpoint (T020).
- US3 builds on US1's `apiSource` (T023).
- US5's deploy job (T039) needs the database (T018) and Dockerfile (T037); T046 needs the owner.
- Polish after all stories.

## Parallel examples

- After T005: T006, T010, T011, T012 run in parallel.
- In US1: T021 alongside T022–T025 (API tests vs web code).
- In US3: T033 alongside T032.
- In US5: T036 alongside T035.

## Implementation strategy

MVP is US2 plus US1: every route computed and openable by address against a local API. US4 and US3 make it consistent and robust; US5 delivers it live. Commit after each user story (owner's standing instruction).

## File names as built (review round 1)

Some tests landed in files other than those named above: T022 in `web/tests/unit/selection.test.ts`; T023, T024 and T030 in `web/tests/unit/api-source.test.ts`; T025 and T031 in `web/tests/component/api-route.test.tsx`; T026 and T032 in `web/tests/e2e/api-route.spec.ts`; T029's API-side check in `api/tests/test_expectations.py`.

## Review round 1 fixes

- [X] T047 Showcase routes: documents list every itinerary; `check_showcase_route` also checks comparisons and disruption notes; the explorer adds the itineraries a file leaves out (`getFullRoute`); the fixture's LIT-LGA document has one more itinerary than its file; spec, contracts and data model amended
- [X] T048 `api-checks` added to the `main` ruleset's required checks
- [X] T049 Rate limits key on the last `X-Forwarded-For` entry; uvicorn's proxy handling off; spoofing test
- [X] T050 `transfer` accepts one to three ASCII digits only
- [X] T051 Deploy job checks the package is private with a data-free placeholder before pushing the data-bearing image
- [X] T052 `/v1/health` reports `image_commit`; the smoke check waits for the deployed commit
- [X] T053 `DataVersion.git_commit`; `serve` takes the published files' commit and refuses when pipeline code or configuration changed since
- [X] T054 The waking message appears after one second without an answer
- [X] T055 Addresses are upper-cased; a malformed route is told plainly that it is not covered
- [X] T056 Seven more synthetic routes: the transfer-rate cross-check covers 20 routes
- [X] T057 Screenshots of the three route messages at 360 and 1280 px; an axe check of "unavailable"; the Retry button has a 44 px target
- [X] T058 Nits: `gzip;q=0` honored and per-representation ETags; data-model's startup-check text corrected; this file's names
- [X] T059 Review round 4: a "no service" state ("Only the example routes are available here"); a check that the lock and the published manifest name the same build; the API's DuckDB connection uses one thread; a batch-boundary test; the transfer range tied to `max_layover_min`; the attempt timeout covers the body; `serve --check` no longer writes the manifest

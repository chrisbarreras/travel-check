# Tasks: Trips with Two Stops

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/api.md](contracts/api.md), [contracts/ui.md](contracts/ui.md), [quickstart.md](quickstart.md)

**Tests**: required (constitution II).

## Phase 1: Setup

- [X] T001 Record feature 009's live check in `specs/009-installable-app/validation.md`, and tick T019 in its tasks.md

## Phase 2: Foundational (calculation and data)

- [X] T002 Models in `pipeline/src/flight_pipeline/api_models.py` with the rules of data-model.md: `TwoStopTrip.legs`, `TwoStopTrip.connections`, `TwoStopTrip.status`, `TwoStopTrip.rate`, `TwoStopTrip.count_worked`, `TwoStopTrip.months`, `TwoStopRoute.trips`, `TwoStopLookup.outcome`, `TwoStopLookup.travel_order`, `TwoStopLookup.matches`. Regenerate `shared/`
- [X] T003 Sold two-stop routings (FR-001) in `pipeline/src/flight_pipeline/prepare/db1b.py`, with a test of the minimum and of a selling airline that is not recorded
- [X] T004 `match_connections` in `pipeline/src/flight_pipeline/itineraries.py`: the one-stop matching for given slot pairs
- [X] T005 `pipeline/src/flight_pipeline/two_stop.py`: candidates, days, results and usual schedules (FR-002 to FR-007). Tests on hand-counted days in `pipeline/tests/unit/test_two_stop.py`: each kind of failure, midnight, the end of the period, recurrence of the whole trip, partner airlines, layover limits
- [X] T006 Tables, validation, digest and recount (SC-001, SC-002) in `two_stop.py`, `serve.py`, `serve_stage.py` and `cli.py`, with tests for tampered tables and a trip in the synthetic year from ticket file to database

## Phase 3: US1, look up three flights (P1)

- [X] T007 [US1] `GET /v1/two-stop/lookup` in `api/src/travelcheck_api/two_stop.py`, `store.py` and `app.py`, with fixture trips (`api/tests/fixtures/two_stop.py`) and tests in `api/tests/test_two_stop.py`
- [X] T008 [US1] Three flights in `web/src/search/parse.ts` (FR-012, D42), `web/src/data/api.ts`, `web/src/search/useSearch.ts` and `LookupPanel.tsx`; the card and the result in `web/src/search/TwoStop.tsx` (FR-011). Unit and component tests for every state of contracts/ui.md

## Phase 4: US2, browse (P2)

- [X] T009 [US2] `GET /v1/two-stop/routes/{pair}` and `/v1/two-stop/airports` (FR-009), with tests, and a test that the one-stop answers are unchanged (FR-010)
- [X] T010 [US2] The merged airport choices and the separate list in `web/src/search/BrowsePanel.tsx` and `TwoStop.tsx` (FR-013), with component tests

## Phase 5: Data and polish

- [X] T011 Browser tests: `web/tests/e2e/search.spec.ts`, `web/tests/a11y/axe.spec.ts`, `web/tests/keyboard/keyboard.spec.ts`, `web/tests/visual/search.spec.ts` (FR-015, SC-005)
- [X] T012 Build the tables on the full data, validate, and time the endpoints in `api/scripts/benchmark.py` (SC-001 to SC-004). Extend `api/scripts/smoke.py`
- [ ] T013 Publish the database and commit `api/data.lock.json`
- [X] T014 Docs: `docs/methodology.md` (FR-014), `docs/architecture.md`, `docs/roadmap.md`, `README.md`
- [ ] T015 `validation.md`; review rounds until APPROVE, recorded in `review.md`
- [ ] T016 PR, merge when the checks pass, live check; record it

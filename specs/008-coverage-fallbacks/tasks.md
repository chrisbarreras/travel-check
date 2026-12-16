# Tasks: Coverage Fallbacks

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/api.md](contracts/api.md), [quickstart.md](quickstart.md)

**Tests**: required (constitution II). Calculations, pipeline and schema code are test-first.

## Phase 1: Setup

- [X] T001 Record feature 007's live check in `specs/007-route-search/validation.md`, and tick T038 in its tasks.md

## Phase 2: Foundational

- [X] T002 Write `shared/test-cases/small-sample.json` (hand-computed Wilson cases: 0 of 5, 5 of 5, 8 of 10, 6 of 7, 4 of 7, 29 of 29, below the floor, at the minimum). Write failing tests in `pipeline/tests/unit/test_fallbacks.py` for `wilson_tenths`, `small_sample` (`SmallSample.observed_days`, `SmallSample.count`, `SmallSample.low_tenths`, `SmallSample.high_tenths` per data-model.md), `band`, `time_of_day`, `record_row`, `pool_rows` and `not_covered` (each reason in research R4)
- [X] T003 Implement `pipeline/src/flight_pipeline/fallbacks.py` to pass T002
- [X] T004 Write failing model tests in `pipeline/tests/unit/test_api_models.py` for the rules of data-model.md: `FlightRecord.on_time_rate`, `FlightRecord.status`, `FlightRecord.small_sample`, `FlightRecords.legs`, `HubPool.status`, `HubPool.rate`, `NotCovered.hub`, `NotCovered.layover_min`, `NotCovered.hub_pool`, `LookupMatch.small_sample`, `Lookup.not_covered`, `Lookup.alternatives`, `PairCoverage`, `SmallSamples`. Then implement them in `api_models.py` and regenerate `shared/`
- [X] T005 Extend `serve_search.build`: the `flight_records` table (from a `flights` source table), the `hub_pools` table, `search_itineraries.hub_arr_local_min`, a `route_id` index, `meta.search` (SearchParameters) and schema 1.2.0. Extend `validate_database` and `content_digest`. Tests in `pipeline/tests/unit/test_serve_db.py` and `pipeline/tests/integration/test_serve_search.py`
- [X] T006 Extend the API fixture with flights for each reason: a pair with no meeting airport, a pair meeting at a non-hub, a pair outside the layover limits, and a pair at ATL that is not built. Add thin itineraries at 4, 5 and 29 days, and a number on two legs. Extend the store's helpers (`records_for`, `pool_for`, `alternatives`, `small_samples`, `pair_coverage`)

## Phase 3: US1, not covered together (P1)

- [X] T007 [US1] Failing tests in `api/tests/test_fallbacks.py` for each reason, the facts, the hub pool (ok and too few) and the alternatives with their total. Then implement them in `api/src/travelcheck_api/lookup.py`
- [X] T008 [US1] Web: `web/src/search/fallbacks.tsx` (NotCoveredView, HubPoolView) shown by `LookupPanel.tsx` for `no_covered_connection`, with alternatives and a link that opens browse for that pair. Component tests in `web/tests/component/find-trip.test.tsx`

## Phase 4: US2, a flight's record (P1)

- [X] T009 [US2] `records` in every lookup: tests in `api/tests/test_fallbacks.py` (a recount on the fixture, a number on two legs, a number not in the data). Then implement
- [X] T010 [US2] Web: FlightRecordView in `fallbacks.tsx`, shown for each asked flight, labelled "this flight, not the connection". Component tests

## Phase 5: US3, small samples (P2)

- [X] T011 [US3] `LookupMatch.small_sample` and `GET /v1/routes/{id}/small-samples`: tests at 4, 5, 29 and 30 days. Then implement
- [X] T012 [US3] Web: SmallSampleText in lookup rows, flight records and browse rows (fetched with the route). Component tests check that no percentage appears below 30 days (SC-003)

## Phase 6: US4, pair coverage in browse (P3)

- [X] T013 [US4] `GET /v1/coverage/{pair}`: tests in `api/tests/test_coverage.py`. Then implement
- [X] T014 [US4] Web: the browse no-itinerary message gains the reverse link and the hubs. Component test

## Phase 7: Data and polish

- [ ] T015 Run `serve-search` and `--validate` on the full data; record the counts in `specs/008-coverage-fallbacks/validation.md`
- [ ] T016 [P] `api/scripts/fallback_check.py` (SC-001) with a fixture test; run it on the full data and record the result
- [ ] T017 [P] Benchmark: add records and fallback paths to `benchmark.py --search`; run it and record the result
- [ ] T018 Extend `smoke.py` with the coverage endpoint; publish; commit the lock
- [X] T019 [P] E2E, axe and keyboard tests for the new states in `web/tests/e2e/search.spec.ts`, `web/tests/a11y/axe.spec.ts` and `web/tests/keyboard/keyboard.spec.ts`; update the visual references in Docker
- [ ] T020 [P] Docs: methodology (flight records, hub pools, small samples, reasons), architecture, README, roadmap
- [ ] T021 Independent review rounds until APPROVE; `review.md`
- [ ] T022 PR, wait for green checks, merge, verify live

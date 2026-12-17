# Tasks: More Data

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md)

## Phase 1: Configuration

- [x] T001 Source periods in `pipeline/src/flight_pipeline/config.py` and `config/phase1.toml`: any 12 months, `sources.db1b.quarters`, `sources.t100.start/end`; `[search]` and `[two_stop]`; tests in `pipeline/tests/unit/test_config_phase1.py` (FR-001 to FR-004, FR-008)
- [x] T002 Use them in `pipeline/src/flight_pipeline/cli.py`, `showcase/assemble.py`, `serve_stage.py`, `fallbacks.py`, `two_stop.py`
- [x] T003 Download and pin the source files (FR-006)

## Phase 2: User Story 2, connections at any airport

- [x] T004 [US2] `connecting` in `hub_selection.json`; every build of trips uses it (`stages.py`, `serve_stage.py`); integration test with a sold connection outside the selected hubs (FR-005)
- [x] T005 [US2] The reason for an airport without sold connections in `fallbacks.py`, `api/` and `web/src/search/fallbacks.tsx` (FR-011)

## Phase 3: User Story 3, answers about one day

- [x] T006 [US3] Masks and states in `serve_search.py`, `api_models.py` (schema 1.4.0) and `api/src/travelcheck_api/lookup.py`, with tests (FR-009)
- [x] T007 [US3] Texts in `web/src/search/LookupPanel.tsx`; two equal numbers in a link in `parse.ts` (FR-010, FR-012)

## Phase 4: User Story 1, the rebuild

- [x] T008 [US1] Disruption notes of the new period in `config/disruption_notes.toml` (FR-007)
- [x] T009 [US1] Full run: prepare to publish, then `serve` (FR-013, FR-014)
- [ ] T010 [US1] Check SC-001 to SC-005 on the full data
- [ ] T011 [US1] Example-based tests, screenshots and the offline copy

## Phase 5: Documents and release

- [ ] T012 ADR-0020, methodology, roadmap, README; no old period left (SC-006)
- [ ] T013 Publish the database; lock file
- [ ] T014 `validation.md`; review rounds until APPROVE, recorded in `review.md`
- [ ] T015 PR, merge when the checks pass, live check; phase summary for the owner

# Tasks: Route Search

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: required (constitution II). Pipeline, schema and lookup code is test-first: write the failing test, then the code. UI code ships with its tests in the same change.

## Format: `[ID] [P?] [Story] Description`

---

## Phase 1: Setup

- [X] T001 Confirm the mask key before building on it: a test in `pipeline/tests/integration/test_serve_search.py` checks on the synthetic pipeline run that `daily.day_offset` of each itinerary equals (inbound service date − period start) for its paired days in `itinerary_days`. Record the result in research.md R4
- [X] T002 [P] Bump `SCHEMA_VERSION` to 1.1.0 in `pipeline/src/flight_pipeline/serve.py`, with `read_meta` accepting only 1.1.0. Update the tests that pin the version (`pipeline/tests/unit/test_serve_db.py` and `api/tests/test_store.py`)

---

## Phase 2: Foundational (blocks every story)

- [X] T003 Write failing model tests in `pipeline/tests/unit/test_api_models.py` for every rule in data-model.md:
  - `CoveredAirport.destinations`: sorted, unique, never its own code;
  - `AirportList.airports`: sorted, unique, every destination listed;
  - `FlightRef.airline` and `FlightRef.number`;
  - `MatchedLeg.share_of_days`;
  - `LookupMatch.route_id`, `LookupMatch.hub`, `LookupMatch.legs`, `LookupMatch.connected_on_date`, `LookupMatch.month`;
  - `Lookup.flights` (1 or 2), `Lookup.date_in_period`, `Lookup.history_month`, `Lookup.outcome`, `Lookup.matches`, `Lookup.total_matches`, `Lookup.using_either`, and the validators listed under `Lookup`.
- [X] T004 Implement the models in `pipeline/src/flight_pipeline/api_models.py` to the rules of data-model.md for the fields cited in T003. Add them to `PUBLISHED_API_MODELS`, then regenerate `shared/` with `flight-pipeline schemas`
- [X] T005 Write failing unit tests in `pipeline/tests/unit/test_serve_search.py` for the pure parts of `pipeline/src/flight_pipeline/serve_search.py`:
  - `day_mask(dates, period)`: 46 bytes, bit order, out-of-period dates rejected;
  - `mask_has(mask, day)`;
  - `search_row(itinerary, route_id, slot_in, slot_out, period)`: every column of data-model.md `search_itineraries`, copied from the document, with the monthly arrays;
  - `flight_slot_rows(slots_days, slots, used_slots)`: `days`, `share` and `day_mask` per data-model.md `flight_slots`.
- [X] T006 Implement those functions in `pipeline/src/flight_pipeline/serve_search.py`, then `build(database, itineraries, slots, slots_days)`. It creates the tables `flight_numbers`, `flight_slots` (sorted by airline and number) and `search_itineraries` (ART indexes on `slot_in` and `slot_out`). It reads every route document from the database, writes the rows, and adds the row counts to `meta.measurements` (`search_*`). It leaves `data_version` and the documents unchanged
- [X] T007 Extend `validate_database` and `content_digest` in `pipeline/src/flight_pipeline/serve.py` with the checks of data-model.md "Validation additions". Add a `search_sample` argument that limits the row-versus-document comparison on the full data. Test both on a tampered database in `pipeline/tests/unit/test_serve_db.py`
- [X] T008 Wire the step into the pipeline:
  - add `serve_search.build` at the end of `stage_serve` in `pipeline/src/flight_pipeline/serve_stage.py`;
  - add the command `serve-search` (with `--validate`) to `pipeline/src/flight_pipeline/cli.py`;
  - test in `pipeline/tests/integration/test_serve_search.py` on the synthetic run: the tables are complete, and running `serve-search` again gives the same content digest;
  - extend `pipeline/tests/unit/test_cli.py`.
- [X] T009 Extend the API fixture in `api/tests/fixtures/build_fixture.py` with search tables built by `serve_search.build`. The schedule slots are synthesized from each showcase itinerary's `find.legs` and `daily.day_offset`. Add one flight number that changes during the year, one overnight outbound and one number that is in the data but on no covered slot. Update `api/tests/test_fixture.py`
- [X] T010 Extend `api/src/travelcheck_api/store.py`: the startup check of the search tables (row counts, and showcase rows against their documents); `airports_response()`, built once; and the query helpers `flight_refs`, `slots_for`, `itineraries_for_slots`. Tested through `api/tests/test_airports.py`, `test_lookup.py` and `test_contract.py`, which use the store's helpers (corrected in review round 1)

**Checkpoint**: models, contract, search tables and the fixture are in place, and the API reads them.

---

## Phase 3: User Story 1 - Browse itineraries between two airports (P1)

**Goal**: choose two airports and see and filter every covered itinerary.

**Independent test**: e2e browse on the fixture API: the list order, each filter and the hidden count, the no-itinerary message, and opening a result.

- [X] T011 [US1] Write failing tests in `api/tests/test_airports.py` (contracts/api.md): the shape, `AirportList.airports` and `CoveredAirport.destinations` equal the `routes` table, the ETag and 304, gzip, and the limit kind "other"
- [X] T012 [US1] Implement `GET /v1/airports` in `api/src/travelcheck_api/app.py`. Extend `api/tests/test_contract.py` and regenerate `shared/schemas/api.openapi.json`
- [X] T013 [P] [US1] Write failing tests, then implement `matchAirports` in `web/src/search/airports.ts`, with tests in `web/tests/unit/search-browse.test.ts` ("matchAirports") per contracts/search-ui.md
- [X] T014 [P] [US1] Write failing tests, then implement `browseRows` and `timeOfDay` in `web/src/search/browse.ts` (FR-002, FR-003, the date filter from the clarifications), with tests in `web/tests/unit/search-browse.test.ts`
- [X] T015 [US1] Add `getAirports` to `web/src/data/api.ts` and `routed.ts`, with the same waking logic, validation and version check as routes. Generate its validator in `web/src/data/validate.ts`. Tests in `web/tests/unit/api-source.test.ts`
- [X] T016 [US1] Build the browse components in `web/src/search/FindTrip.tsx` and `web/src/search/Browse.tsx`:
  - an `AirportCombobox` (ARIA combobox);
  - the filters and a date input;
  - the results list, showing the rate with its sample or "insufficient data", the hub, airlines and times;
  - the hidden count;
  - the no-itinerary message (FR-004).

  Each result links to `?route=&itinerary=`. Mount `FindTrip` in `web/src/App.tsx` and add styles in `web/src/styles/`. Component tests go in `web/tests/component/find-trip.test.tsx` ("browse by airports")
- [X] T017 [US1] Write the e2e test `web/tests/e2e/search.spec.ts` (browse part) with request routing to the fixture's exported JSON. Extend `api/tests/fixtures/export_json.py` with airports and lookups. Add keyboard tests for the combobox and results to `web/tests/keyboard/keyboard.spec.ts`, and the browse states to `web/tests/a11y/axe.spec.ts`

**Checkpoint**: US1 works against the fixture API.

---

## Phase 4: User Story 2 - Find an itinerary from pasted flight numbers (P1)

**Goal**: paste text with flight numbers, and get the itinerary or a clear reason.

**Independent test**: lookup e2e for found, a date in the period, a date outside it, a number not in the data, no connection, one number, three numbers, unreadable text, reversed order.

- [X] T018 [US2] Write failing tests in `api/tests/test_lookup.py` for each row of the contracts/api.md table, plus:
  - parameter errors, leading zeros and lower case;
  - the period's edge dates and an overnight outbound;
  - a number that changed during the year, with and without a date;
  - the 50-row cap with `Lookup.total_matches`;
  - the order and determinism;
  - `LookupMatch.month` for an out-of-period date, including insufficient data;
  - the limit kind "other".
- [X] T019 [US2] Implement `api/src/travelcheck_api/lookup.py` (parse parameters, match, order, build `Lookup`) and `GET /v1/lookup` in `app.py`, with the cache headers and ETag. Extend `test_contract.py` and regenerate the OpenAPI document
- [X] T020 [P] [US2] Write failing tests, then implement `parseTrip` and `monthFor` in `web/src/search/parse.ts`, and the code, name and regional-operator list in `web/src/search/airlines.ts` (research R6). The fixtures in `web/tests/fixtures/trip-texts.ts` are at least 10 real-world formats, written without personal data (SC-005), plus negative cases. Tests go in `web/tests/unit/parse-trip.test.ts`
- [X] T021 [US2] Add `lookup(query)` to `web/src/data/api.ts` and `routed.ts`, with validation and the version check. Tests in `web/tests/unit/api-source.test.ts`
- [X] T022 [US2] Build the `PasteBox` and `LookupResult` components in `web/src/search/Lookup.tsx`: what was read, the extra numbers as buttons, every message in contracts/search-ui.md, history labelling, the swapped notice and the one-number cap. Component tests go in `web/tests/component/find-trip.test.tsx` ("paste flight numbers", "review round 1"), with one case per message and a check that no rate is shown on any not-found outcome (SC-003)
- [X] T023 [US2] Add the paste part of `web/tests/e2e/search.spec.ts`, plus keyboard and axe coverage for the lookup states

**Checkpoint**: US1 and US2 work against the fixture API.

---

## Phase 5: User Story 3 - Share a lookup as a link (P2)

**Goal**: `/check?flights=…&date=…` runs the same lookup.

**Independent test**: open a found link, a not-found link, a future-date link and a malformed link.

- [X] T024 [P] [US3] Write failing tests, then implement `parseCheckLink` and `checkLink` in `web/src/search/parse.ts`. Tests go in `web/tests/unit/parse-trip.test.ts` ("the check link"), including the round trip
- [X] T025 [US3] Add `/check` routing in `web/src/App.tsx`: the flight-number tab, the address updated with `history.replaceState` when a lookup finishes, and messages for an unreadable link. Make `web/vite.config.ts` write `check/index.html`, and check after every build that `check/index.html` equals `index.html` in `web/scripts/check-data-copy.mjs`
- [X] T026 [US3] Add the e2e cases for the link to `web/tests/e2e/search.spec.ts`: found, not found, future date, malformed, `/check` and `/check/`

---

## Phase 6: User Story 4 - Search while the data service is asleep (P3)

**Goal**: waking, unavailable with Retry, and the showcase fallback.

**Independent test**: delayed and blocked API in e2e.

- [X] T027 [P] [US4] Write failing tests, then implement `showcaseLookup` in `web/src/search/showcase.ts` (research R10), with tests in `web/tests/unit/search-showcase.test.ts`
- [X] T028 [US4] Add the search load states (waking, unavailable, version mismatch, examples only) to `FindTrip`, with the showcase pairs in browse and the showcase lookup in the paste box while the service is unavailable. A version mismatch is shown as unavailable, as for routes (feature 006). Component tests go in `web/tests/component/find-trip.test.tsx` ("without the data service", Retry in "review round 1")
- [X] T029 [US4] Add to the e2e test `web/tests/e2e/search.spec.ts` ("while the data service sleeps"): a delayed answer shows the waking message, a blocked API shows unavailable with Retry, and the showcase stays searchable (SC-007). Add axe coverage of these states in `web/tests/a11y/axe.spec.ts`

---

## Phase 7: Data, deploy and polish

- [X] T030 Run `flight-pipeline serve-search` and then `serve-search --validate` on the full database, after checking its sha256 against `api/data.lock.json`. Record the counts, the size growth and the duration in `specs/007-route-search/validation.md`
- [X] T031 [P] Extend `api/scripts/benchmark.py` with airports and lookups (research R9) and run it on the full database. Record the 95th percentiles for SC-004 in validation.md
- [X] T032 [P] Write `api/scripts/lookup_coverage.py` (SC-002: every itinerary found by its most common numbers), with a test on the fixture in `api/tests/test_lookup_coverage.py`. Run it on the full database and record the result
- [X] T033 Extend `api/scripts/smoke.py` with checks of airports, a found lookup and a not-found lookup, using real numbers taken from the lock's showcase routes. Make `api/scripts/publish_data.py` end the release tag with the content digest. Update the tests in `api/tests/test_smoke.py` and `api/tests/test_publish_data.py`
- [X] T034 Publish: run `publish_data.py`, then commit `api/data.lock.json`
- [X] T035 [P] Add the phone-width visual tests for the browse list and a lookup result in `web/tests/visual/search.spec.ts`, with reviewed reference images. Check the bundle and Lighthouse budgets
- [X] T036 [P] Update the docs:
  - `docs/architecture.md` (search tables and endpoints);
  - `docs/methodology.md` (how a lookup matches numbers and dates; history is not a forecast);
  - `README.md` (search and the `/check` link);
  - `docs/roadmap.md` (mark route-search as done);
  - quickstart.md as run.
- [ ] T037 Run the complete suite (quickstart section 1), then the independent `feature-reviewer` rounds, until the verdict is APPROVE. Save the result to `specs/007-route-search/review.md`
- [ ] T038 Open the pull request. When the checks are green, merge it (owner instruction of 2026-12-15). Then verify the live deployment: smoke, `/check` on Pages, and the timings in validation.md

---

## Dependencies

- Setup → Foundational → US1 and US2. US1 and US2 are independent of each other after Foundational.
- US3 needs US2. US4 needs US1 and US2.
- T030–T034 need Foundational and T019. T038 needs everything.

## Parallel opportunities

- T013 and T014 (pure browser functions), and T020 alongside the API tasks T018–T019.
- T024 and T027, once US2 exists.
- T031, T032, T035 and T036.

## Implementation strategy

The MVP is US1 plus US2 on the fixture API, then the data step (T030–T034), so that the deploy carries both. US3 and US4 are small and ship in the same pull request.

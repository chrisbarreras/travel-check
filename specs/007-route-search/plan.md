# Implementation Plan: Route Search

**Branch**: `007-route-search` | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)

**Approval**: on 2026-12-15 the owner asked for Phase 2 to run unattended. Decisions are adopted as recommended and logged in [../phase2-decisions.md](../phase2-decisions.md), and the implementer merges once the checks pass. This instruction stands in for the plan approval.

## Summary

- **Browse**: built in the browser from the existing route document. The new `GET /v1/airports` supplies covered airports with cities and their covered arrivals.
- **Paste box and link**: a pure parser in the browser reads the flight numbers and date. The new `GET /v1/lookup?flights=…&date=…` answers from three precomputed tables:
  - `flight_numbers`;
  - `flight_slots`: flight number → schedule slot, with a day mask;
  - `search_itineraries`: slot → itinerary, with the result, the monthly results and a paired-day mask.
- **Building the tables**: a new pipeline step, `serve-search`, adds them to the published database from its own route documents and the stage outputs. The data version stays the same, so there is no showcase republish and no 92-minute rebuild (research R2).
- **The `/check` address**: works on GitHub Pages through a copied app shell (research R7).
- **Fallback**: without the service, the 12 showcase routes stay searchable from the static files (research R10).

## Technical Context

- **Languages**: Python 3.13 for the pipeline and the API, and TypeScript with React 19 for the explorer. Both are as in feature 006.
- **New dependencies**: none.
- **Storage**: the existing read-only DuckDB file. Schema 1.1.0 adds three tables, an estimated 40–60 MB (research R3, R4).
- **Testing**:
  - pytest for `serve-search` on the fixture database and for the API endpoints;
  - Vitest for the parser, link, type-ahead, browse rows and showcase lookup, and for the components;
  - Playwright with request routing for the browse, paste, `/check`, waking and fallback flows, plus axe, keyboard and phone-width visual checks.
- **Target**: as in feature 006: Render's free tier (512 MB, 0.1 CPU) and GitHub Pages.
- **Performance**:
  - SC-004: 1 s at the 95th percentile once awake. The local single-thread target is 100 ms (research R9).
  - The web bundle grows by about 8 KB compressed, within feature 003's limits.
- **Scale**: 255 airports, 24,297 pairs, 146,444 itineraries and 34,430 flight numbers. One number can be used by up to 1,237 itineraries.

## Constitution Check

| Principle | Status | How |
|---|---|---|
| I. Statistical honesty | Pass | Every rate a search shows is copied from the itinerary's own document, with its sample and the period. Below 30 paired days it shows "insufficient data" with the count. A month from outside the period is labelled as history and never as a forecast. A minimum-rate filter excludes insufficient data and says so. Not-found cases never show a guessed result |
| II. Automated verification | Pass | `serve-search` and the lookup are test-first on fixtures. Every search row is checked against its document. SC-002 is checked over the full data by a script. The parser has at least 10 fixtures. Browser tests use request routing, with no network |
| III. Thin slices | Pass | Spec out-of-scope list present. Fallbacks, multi-stop and more data are separate features (D1). Without the API, the site still works |
| IV. One data contract | Pass | New response models in `api_models.py`. The OpenAPI document and TypeScript types are generated, and CI fails when they are stale. Local times come from the documents; masks are keyed by the inbound flight's service date |
| V. Accessible and clear | Pass | Combobox and listbox, labelled filters and live-region messages. Axe, keyboard and phone checks run on the new states. Results show the rate as text with the sample |
| VI. Simplicity | Pass | No new dependency or service. Browse reuses the route document (D7). The index is additive (D8) |
| Data and technology | Pass | ADR-0003 (DuckDB) and ADR-0017 (precomputed, private data behind the API). Pasted text never leaves the browser (D11) |

## Project Structure

```text
pipeline/src/flight_pipeline/
  api_models.py        + CoveredAirport, AirportList, FlightRef, MatchedLeg, LookupMatch, Lookup
  serve_search.py      new: masks, table builders, validator (pure parts unit-tested)
  serve.py             SCHEMA_VERSION 1.1.0; content_digest and validate_database cover the search tables
  serve_stage.py       stage_serve ends with serve_search.build
  cli.py               + "serve-search" (with --validate)
pipeline/tests/        test_serve_search.py, test_api_models.py (+ lookup models)

api/src/travelcheck_api/
  store.py             airports response at startup; lookup queries
  lookup.py            new: parameter parsing, matching and ordering (pure, given the store's rows)
  app.py               + GET /v1/airports, GET /v1/lookup
api/scripts/           benchmark.py (+ lookups), lookup_coverage.py (SC-002), smoke.py (+ airports, lookup),
                       publish_data.py (tag ends with the content digest)
api/tests/             fixture database gains search tables; test_airports.py, test_lookup.py

shared/                regenerated schemas, OpenAPI and types

web/src/search/
  parse.ts             parseTrip, parseCheckLink, checkLink, monthFor
  airlines.ts          codes, names and regional operators recognized in text
  airports.ts          matchAirports
  browse.ts            browseRows, timeOfDay
  showcase.ts          showcaseLookup
  FindTrip.tsx         the tabs, AirportCombobox, BrowseFilters, BrowseResults, PasteBox, LookupResult
web/src/data/          api.ts: getAirports, lookup (same waking logic); routed.ts: search sources
web/src/App.tsx        /check routing; the FindTrip section above the explorer
web/vite.config.ts     writes check/index.html
web/tests/             unit (parse-trip with fixtures, browse, airports, showcase lookup), component (FindTrip
                       states), e2e/search.spec.ts, keyboard and a11y additions, visual (phone width)
```

## Phases of work (detailed in tasks.md)

| Phase | Work |
|---|---|
| Foundations | models and generated contract; `serve-search` test-first; the fixture database; schema 1.1.0 |
| US1 (P1) | `/v1/airports`; `matchAirports`, `browseRows`; combobox, filters and results; opening in the explorer |
| US2 (P1) | `/v1/lookup`; `parseTrip` with fixtures; paste box and result messages |
| US3 (P2) | `parseCheckLink` and `checkLink`; `/check` routing and `check/index.html`; address updates |
| US4 (P3) | waking and unavailable states for search; `showcaseLookup` fallback |
| Data | `serve-search` on the full data; validation; benchmark; SC-002 script; publish; lock |
| Polish | smoke additions; docs (architecture, README, methodology note on lookups); review rounds |

## Risks

| Risk | Mitigation |
|---|---|
| The full-data lookup is slower than the target on 0.1 CPU | Sorted tables and ART indexes, and a 50-row cap. The benchmark is run before publishing. Fallback: keep `flight_slots` in memory as a dict (about 30 MB) |
| The memory limit (512 MB) is reached | DuckDB keeps its 256 MB limit. The airports response is about 120 KB. Startup memory is measured in the smoke test |
| `daily.day_offset` is keyed differently than assumed | A test checks the masks against `slots_days` on the fixture |
| GitHub Pages does not keep the query on the `/check` → `/check/` redirect | The links the page writes use `/check/?…`. The smoke test checks both |

## Complexity Tracking

| Addition | Why needed | Simpler alternative rejected because |
|---|---|---|
| Three tables and two bit masks | FR-007 (match by the day's number), FR-009 (did not connect that day), SC-004 | Decompressing documents per request is too slow on 0.1 CPU for one-number lookups (research R4) |
| `serve-search` as a separate step | Adds the index without changing the data version | A full rebuild forces a showcase republish for identical numbers (research R2) |

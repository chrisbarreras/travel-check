# Implementation Plan: Coverage Fallbacks

**Branch**: `008-coverage-fallbacks` | **Date**: 2026-12-16 | **Spec**: [spec.md](spec.md)

**Approval**: the owner's instruction of 2026-12-15 (run Phase 2 unattended, adopt the recommended decisions, merge when checks pass) stands in for the plan approval.

## Summary

`serve-search` adds two tables, `flight_records` and `hub_pools`, and a hub arrival column, with no change to the data version (D8, D24). The lookup then returns:
- each asked flight's records;
- for two flights that do not form a covered itinerary, the reason with its facts, the hub pool and the covered alternatives;
- small-sample counts with a Wilson range.

Two small endpoints serve browse: the small samples of a pair's itineraries, and the pair's coverage facts. The web shows all of it in the existing "Find a trip" panels.

## Technical Context

- **Languages:** Python 3.13 (pipeline and API) and TypeScript with React 19 (web).
- **Dependencies:** no new ones.
- **Storage:** the existing DuckDB file, schema 1.2.0, with about 15 MB more data.
- **Testing:**
  - pytest: the pure functions (records, pools, Wilson, reasons) and the endpoints on the fixture;
  - Vitest: formatting and components;
  - Playwright: lookups, axe and keyboard;
  - shared Wilson cases in `shared/test-cases/small-sample.json`.
- **Performance:** a local 95th percentile of 100 ms for every lookup type (SC-004).

## Constitution Check

| Principle | Status | How |
|---|---|---|
| I. Statistical honesty | Pass | Every figure states its definition, sample and period. The record and the hub pool are labelled as what they are, not the connection. Below 30 days there is no rate; from the floor of 5 there are counts with a plain range, never a percentage, rank or filter. No guessed rates for reasons |
| II. Automated verification | Pass | The calculations are test-first, with hand-computed fixtures. The validator recounts on the full data. The Wilson cases are shared |
| III. Thin slices | Pass | The out-of-scope list is in the spec; the explorer's detail view is deferred |
| IV. One contract | Pass | The new models are Pydantic, with generated types and OpenAPI |
| V. Accessible and clear | Pass | Text-labelled messages in live regions, the existing axe and keyboard checks, and phone layouts |
| VI. Simplicity | Pass | No new service or dependency. The tables are added by the existing step |

## Project Structure

```text
pipeline/src/flight_pipeline/
  api_models.py        + SmallSample, FlightRecord, FlightRecords, HubPool, NotCovered, SmallSamples,
                         PairCoverage, SearchParameters; Lookup and LookupMatch extended
  fallbacks.py         new: wilson_tenths, small_sample, band, time_of_day, record rows, pool rows,
                         not_covered (pure, test-first)
  serve_search.py      builds flight_records and hub_pools, adds hub_arr_local_min, publishes
                         meta.search; schema 1.2.0
  serve.py             validator and digest cover the new tables
shared/test-cases/small-sample.json

api/src/travelcheck_api/
  store.py             records_for, pool_for, alternatives, small_samples, pair_coverage
  lookup.py            records, not_covered, alternatives, small_sample
  app.py               + /v1/routes/{id}/small-samples, /v1/coverage/{pair}
api/tests/             test_fallbacks.py, test_coverage.py; fixture gains flights for each reason

web/src/search/
  fallbacks.tsx        FlightRecordView, NotCoveredView, HubPoolView, SmallSampleText
  LookupPanel.tsx      shows records, reasons, pool, alternatives
  BrowsePanel.tsx      small-sample lines; pair coverage on the no-itinerary message
web/tests/             component tests per state; e2e and axe additions
```

## Phases

| Phase | Work |
|---|---|
| Foundations | models, `fallbacks.py` test-first, tables, validator, schema 1.2.0, fixture |
| US1 | not-covered reasons, hub pool and alternatives in the lookup; web views |
| US2 | flight records in the lookup; web view |
| US3 | small samples in lookups and the browse endpoint; web lines |
| US4 | the coverage endpoint; browse message |
| Data and polish | rebuild the search tables on the full data, validate, benchmark, SC-001 run, publish, lock, docs, review, PR |

## Complexity Tracking

None: no new dependency or service.

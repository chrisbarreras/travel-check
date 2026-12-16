# Implementation Plan: Trips with Two Stops

**Branch**: `010-multi-stop` | **Date**: 2026-12-16 | **Spec**: [spec.md](spec.md)

**Approval**: the owner's instruction of 2026-12-15 (run Phase 2 unattended, adopt the recommended decisions, merge when checks pass) stands in for the plan approval.

## Summary

The pipeline takes the sold two-stop routings from the ticket sample, matches each of a trip's two connections with the existing one-stop code, and joins them on the day of the middle flight. `serve-search` adds the trips to the API database. Three endpoints serve them: a lookup of three flights, a list for two airports, and the airports. "Find a trip" shows them as cards.

## Technical Context

- **Languages:** Python 3.13 (pipeline and API), TypeScript with React 19 (web). No new dependency.
- **Storage:** the existing DuckDB file, schema 1.3.0.
- **Testing:** pytest with hand-computed fixtures for every counting rule, and an independent recount on the full data; Vitest for parsing and components; Playwright for lookup, browse, axe and keyboard.
- **Performance:** 100 ms at the 95th percentile locally (SC-003).

## Constitution Check

| Principle | Status | How |
|---|---|---|
| I. Statistical honesty | Pass | One definition, "the whole trip worked", with its sample and period on every rate. Rates are never multiplied. Minimum 30 days. One-stop and two-stop results are not ranked together |
| II. Automated verification | Pass | Counting rules are test-first on hand-computed days. Every trip is checked for consistency, and a sample is recounted with separate code |
| III. Thin slices | Pass | Out-of-scope list in the spec: no map, explorer, slider or offline copy |
| IV. One contract | Pass | New Pydantic models; generated types |
| V. Accessible and clear | Pass | Text in cards and native `details`; existing axe, keyboard and phone checks extended |
| VI. Simplicity | Pass | Each connection runs through the existing matching and outcome code. No new service, stage or dependency |

## Project Structure

```text
pipeline/src/flight_pipeline/
  prepare/db1b.py      + sold two-stop routings (three flights)
  itineraries.py       + match_connections: the daily matching for given slot pairs
  two_stop.py          new: candidates, trip days, results, recount, tables
  api_models.py        + TwoStopTrip and its parts, TwoStopRoute, TwoStopLookup
  serve.py, cli.py     schema 1.3.0; the step in `serve-search` and `serve`; validation and digest
api/src/travelcheck_api/
  two_stop.py          new: lookup of three flights
  store.py, app.py     reads; GET /v1/two-stop/lookup, /v1/two-stop/routes/{pair}, /v1/two-stop/airports
web/src/search/
  TwoStop.tsx          new: the card, the list and the three-flight result
  parse.ts             three flights
  LookupPanel.tsx, BrowsePanel.tsx, useSearch.ts, data/api.ts
```

## Complexity Tracking

None.

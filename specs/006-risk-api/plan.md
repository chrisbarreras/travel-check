# Implementation Plan: Risk API

**Branch**: `006-risk-api` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

**Approval**: the owner's standing instruction (2026-11-25, repeated on 2026-11-28 with "start phase 2") approves this spec and plan. The merge decision stays with the owner.

## Summary

- **Pipeline**: a new stage, `serve`, runs the unchanged Phase 1 method over every built itinerary in batches of origin airports: 146,444 itineraries on 24,297 pairs.
  - It precomputes every value, including about 311,000 paired bootstrap intervals in parallel.
  - It writes one read-only DuckDB file of gzip-compressed route documents in the Phase 1 `RouteFile` shape, plus the airports and the measurements.
- **API**: a new FastAPI service in `api/` looks routes up by id and returns the stored documents. It computes only the cheap transfer-time rate, with the pipeline's own `slider.recompute`.
- **Explorer**: reads non-showcase routes from the API by address, with the static showcase as the instant fallback and waking logic for the free tier.
- **Deployment**: CI builds a private image with the private data and deploys it to Render's free tier.

The key planning finding is that precomputing every interval is required to meet the response-time target on 0.1 CPU (research R1). The spec was revised to match.

## Technical Context

- **Languages**:
  - Python 3.13: the pipeline, and the API as a new uv project that depends on the pipeline package;
  - TypeScript: the explorer.
- **New dependencies**, each pinned to the newest release at least 14 days old:
  - Python: `fastapi`, `uvicorn` (0.54.0);
  - Node: none. The API's types come from the existing pinned generator (research R5, revised).

  No rate-limit library: a 40-line token bucket.
- **Storage**: one DuckDB file, read-only (ADR-0003), about 0.2 GB estimated (research R2). It is built into a private image.
- **Testing**:
  - pytest for the pipeline stage and the API (fixture database, no network);
  - Vitest for the sources, waking logic and cross-check;
  - Playwright with request routing for the browser flows (waking, 404, 429, version mismatch);
  - axe and keyboard checks on the new messages.
- **Target**: Render free web service (512 MB RAM, 0.1 CPU). The explorer stays on GitHub Pages.
- **Performance**: a complete route in at most 1 s at the 95th percentile once awake (SC-004). Checked locally on one core at a 95th percentile of at most 100 ms (research R11). The explorer's existing budgets are unchanged; the API source adds about 2 KB.
- **Scale**: 24,297 route documents. The largest route has 63 itineraries.

## Constitution Check

| Principle | Status | How |
|---|---|---|
| I. Statistical honesty | Pass | The same models and definitions as Phase 1. Every rate carries its sample and period; below 30 paired days, "insufficient data" with counts only, also in `TransferRate`. Service data is accepted only with the same data version as the static definitions (FR-012). No number is shown while waking or unavailable |
| II. Automated verification | Pass | The stage and API are test-first. The shared slack-feasibility cases run in the pipeline, the API and the browser, and an expectations file cross-checks them (SC-003). The browser tests stand in for the API with request routing, so they use no network. The CI jobs block merges |
| III. Thin, deployable slices | Pass | Phase 2's first feature; out-of-scope list in the spec. The explorer works without the API, so each step deploys safely |
| IV. One data contract | Pass | Response models are Pydantic in the pipeline package. The OpenAPI document and the TypeScript types are generated, and CI fails when either is stale |
| V. Accessible and clear | Pass | The waking, unavailable and not-covered messages are live regions with keyboard-reachable actions. Non-showcase routes use the same components as showcase routes, so the existing axe, keyboard and phone checks apply |
| VI. Simplicity, replaceable providers | Pass, with one addition | Precomputing removes a cache. A route is one lookup. The data source sits behind the existing `DataSource` interface. The addition: a second deployable (`api/`), which ADR-0001 planned for Phase 2. No avoided tools (no Redis, queues or Kubernetes) |
| Data and technology | Pass | ADR-0002 (FastAPI) and ADR-0003 (DuckDB). A new ADR-0017 records static plus API, the hosting, the private data, and precomputing. The derived data stays out of git (FR-020). Secrets live only in Actions and Render |

## Project Structure

```text
pipeline/src/flight_pipeline/
  api_models.py            DataVersion, Health, CoveredRoute, RouteList, ApiRoute, ApiItinerary, TransferRate, ApiError
  serve.py                 batch planning, route documents, database writer and validator (pure parts unit-tested)
  stages.py                + stage_serve (batches -> itinerary_days -> default classification -> insights -> documents)
  cli.py                   + "serve" command (with --check: rebuild to a temporary file, compare bytes); run ends with serve
pipeline/tests/            test_serve.py (fixture run, showcase byte equality, determinism), test_api_models.py

api/                       new uv project "travelcheck-api" (depends on ../pipeline)
  src/travelcheck_api/
    app.py                 FastAPI app, routes, error handlers, headers
    store.py               read-only DuckDB access and startup checks
    limits.py              token-bucket rate limiter
    settings.py            database path, allowed origins, limits (environment)
  scripts/openapi.py       writes or checks shared/schemas/api.openapi.json
  scripts/benchmark.py     SC-004 local benchmark
  scripts/smoke.py         post-deploy check
  tests/                   fixtures/ (fixture db builder), test_routes, test_errors, test_limits,
                           test_cors, test_rate_shared_cases, test_contract (responses vs schema)
  Dockerfile               python:3.13-slim, non-root, database copied in at build
  data.lock.json           sha256, bytes, release tag, data version of the private database

shared/schemas/api.openapi.json    generated
shared/types/showcase.ts           + API response types (flight-pipeline schemas)
shared/test-cases/transfer-expectations.json   generated cross-check expectations (SC-003)

web/src/data/
  api.ts                   apiSource with waking logic (injected fetch and clock)
  routed.ts                routedSource
  types.ts                 RouteLoad
web/src/selection/url.ts   accepts any well-formed route id
web/src/explorer/          RouteStatus (waking, unavailable, not covered, reverse covered); airports from the route load
web/tests/                 unit (api source, routed source, url), component (route status), e2e and a11y with request routing

.github/workflows/api.yml  checks (lint, types, tests, openapi and types stale check, image build) on every PR;
                           api-deploy on main (download data, verify sha, build, push private image, deploy hook, smoke)
docs/adr/0017-static-plus-api.md
```

**Structure decision**: a new top-level `api/` (ADR-0002's layout). The API depends on the pipeline package for its models and the shared calculation, so the contract has one source.

## Phases of work (detailed in tasks.md)

| User story | Work |
|---|---|
| Foundations | api/ project, models, the generated contract and its CI check, ADR-0017 |
| US2 (P1) | `serve` stage test-first on fixtures; the full run measured; serve manifest; verify |
| US1 (P1) | API routes and errors; explorer `apiSource` and `routedSource`; address accepts any route; airports from the route |
| US4 (P2) | rate endpoint with the shared cases; the cross-check expectations file |
| US3 (P2) | waking and unavailable states; request-routing browser tests; a11y |
| US5 (P3) | rate limit, CORS, headers; Dockerfile; api.yml with the deploy job gated on secrets; smoke; owner setup |
| Polish | benchmark (SC-004); docs (methodology, architecture, README, roadmap exit criterion); feature review rounds |

## Risks

| Risk | Mitigation |
|---|---|
| The full run needs too much memory or time | Batches of origins with a configured size. The run records its duration and peak batch size; the batch size is lowered if needed |
| Database larger than expected | `max_database_mb` fails the stage. Fallback: drop the daily series from documents and serve it from a separate table, which the plan would revise |
| Render terms change | ADR-0002's recheck at setup. The image runs anywhere that runs containers |
| Owner accounts not yet created | The deploy job is gated on its secrets. Everything else is built and verified first, and the explorer works without the API |

## Complexity Tracking

| Addition | Why needed | Simpler alternative rejected because |
|---|---|---|
| A second deployable (`api/`) | Phase 2's purpose (ADR-0001): search and coverage need a service | Static only cannot do search or the paste box later. It also exposes the full dataset |
| Private data and image | The owner's decision to serve the dataset only through the API | Public data in git or a public image contradicts FR-020 |

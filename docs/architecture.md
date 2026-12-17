# Architecture

Travel Check shows how often a flight connection actually worked, from public U.S. on-time data. A Python pipeline computes everything ahead of time. The 12 showcase routes are static files that the browser loads, checks and formats ([ADR-0001](adr/0001-static-first-delivery.md)). Since Phase 2, every other built route comes from a read-only API that serves the pipeline's precomputed results ([ADR-0017](adr/0017-static-plus-api.md)).

## Data flow

```text
BTS on-time, DB1B, T-100 (pinned by checksum in config/)
        │
        ▼
pipeline/  (Python: flight_pipeline)
  prepare → slots → hubs → itineraries → analyze → curate → insights → publish
        │                                                     │
        │ Pydantic models (the one data contract, ADR-0007)   │
        ▼                                                     ▼
shared/schemas/showcase.schema.json          site-data/showcase/  (committed JSON)
shared/types/showcase.ts  (generated)          index.json, landing.json, manifest.json, routes/*.json
        │                                                     │
        ▼                                                     ▼
web/  (React, TypeScript, Vite)
  build: copies site-data/showcase/ unchanged into dist/data/showcase/ (checked by SHA-256)
         compiles standalone validators from the schema (npm run gen)
  page:  DataSource (web/src/data/)  →  validate  →  cross-check  →  format  →  components
         selection in the address (?route=&itinerary=, web/src/selection/) shared by
         route picker, list, timeline, map (MapLibre, loaded after the first view) and detail
        │
        ▼
GitHub Pages: https://chrisbarreras.github.io/travel-check/
```

- **One contract.** The pipeline's Pydantic models generate the JSON Schema and the TypeScript types. CI fails when they are stale. The web app imports the types through the `@contract` alias, and builds its runtime validators from the same schema. No data shape is written by hand anywhere ([constitution](../.specify/memory/constitution.md), Principle IV).
- **One way in.** Screens read data only through `web/src/data/`, a `DataSource` with `getIndex`, `getLanding`, `getRoute` and `getManifest`. A lint rule forbids `fetch` anywhere else. Every file is validated whole before use, and a bad or missing file gives a plain error state, never partial figures ([contract](../specs/003-web-foundation/contracts/data-access.md)).
- **One selection.** The address holds the route and itinerary (ADR-0010). The list, timeline, map and detail panel read it from there and write to it, so they can't disagree, and back and forward move between selections.
- **Map.** MapLibre 5 with a local, muted style over OpenFreeMap's vector tiles. Path geometry and bounds are pure functions (`web/src/map/geometry.ts`). End-to-end tests read the rendered features from the map instance. Screenshots mask the map, because software rendering can move it by a pixel.
- **One calculation in the browser.** The transfer-time slider recomputes a rate from the published daily slack (ADR-0006), by the rule in `shared/test-cases/slack-feasibility.json`. The pipeline and the browser pass the same cases, and the browser reproduces every published rate at its default setting.
- **Formatting only in the browser.** The page rounds and words values that the pipeline computed: whole percent, whole points, local clock times from the schedule. It does no statistics and no time-zone arithmetic.

## The API (Phase 2, feature `006-risk-api`)

```text
pipeline serve  →  data/derived/phase1/api/travelcheck.duckdb   (every route's complete response, gzip)
        │  publish_data.py: upload to the private repository chrisbarreras/travel-check-data
        ▼
api-deploy (GitHub Actions, on main): download, check sha256 against api/data.lock.json,
        build the private image ghcr.io/chrisbarreras/travel-check-api, deploy hook, smoke check
        ▼
Render free web service: FastAPI (api/), one worker, read-only DuckDB
        ▼
web/src/data/routed.ts: showcase routes from the static files at once;
        any other route from GET /v1/routes/{id}, validated and version-checked
```

- **Static files and the API together** ([ADR-0017](adr/0017-static-plus-api.md)). The explorer's `DataSource` is a combination: index, landing, manifest and the 12 showcase routes always come from the static files, at once; any other route in the address comes from the API. A showcase file shows at most 12 of its route's itineraries, so once the API answers, the explorer adds the rest, without changing any value shown. The free tier sleeps after 15 minutes idle. While it wakes, the page says so and retries (8-second attempts, 5-second pauses, 90-second limit), then says the route is unavailable, with Retry. It never shows a partial or guessed number.
- **Precomputed responses.** The `serve` stage writes each route's complete response once, so a request is one lookup that returns the stored gzip bytes. Only the transfer-time rate is computed per request.
- **The same contract.** The API's response models are Pydantic models in the pipeline package, generated into the same schema and TypeScript types as the showcase files. The OpenAPI document (`shared/schemas/api.openapi.json`) is generated from the app, and CI fails when either is stale.
- **Private data, public code.** The database is not in this repository or in a public image. Its checksum, size and data version are in `api/data.lock.json`. The API returns one route per request, with per-client limits (30 route documents a minute, 600 an hour), so reading everything takes a client over a day.
- **Endpoints:** `/v1/health`, `/v1/routes`, `/v1/routes/{id}`, `/v1/routes/{id}/itineraries/{id}` and `/v1/routes/{id}/itineraries/{id}/rate?transfer=N` ([contract](../specs/006-risk-api/contracts/api.md)), and since feature 007 `/v1/airports` and `/v1/lookup?flights=…&date=…` ([contract](../specs/007-route-search/contracts/api.md)).

## Search (Phase 2, feature `007-route-search`)

- **Index in the same database.** `flight-pipeline serve-search` adds three tables to the API database (schema 1.1.0): `flight_numbers` (every number in the data), `flight_slots` (each number on each slot of a covered itinerary, with a 365-bit day mask) and `search_itineraries` (one row per itinerary, copied from its route document, with the monthly results and a paired-day mask). The route documents and the data version are unchanged, so the static showcase files still match. The full `serve` stage runs the same step, and the validator compares every row with its document.
- **Browse** is built in the browser from the route document the explorer then shows (`web/src/search/browse.ts`). **Lookup** answers from the index with point queries, at most 50 matches with the total.
- **Pasted text stays in the browser.** `web/src/search/parse.ts` reads flight numbers and a date; only those are sent.
- **`/check` on GitHub Pages.** The build writes `check/index.html`, a copy of the app shell, so `/check?flights=…` loads the app without a single-page fallback.
- **Fallback.** Without the API, the example routes stay searchable from the static files (their usual flight numbers).
- **Coverage fallbacks (feature `008-coverage-fallbacks`).**
  - **Tables:** `serve-search` also writes `flight_records`, each flight number's own record per leg from the on-time data, and `hub_pools`, pooled results by hub, layover band and time of day (schema 1.2.0). Their parameters are in `meta.search`.
  - **Lookup:** it returns each flight's records. For two flights that form no covered itinerary, it also returns the reason, the hub pool and covered alternatives.
  - **New endpoints:** `/v1/routes/{id}/small-samples` (counts for thin itineraries in browse) and `/v1/coverage/{pair}` (the other direction and the hubs serving each end).

- **Trips with two stops (feature `010-multi-stop`).**
  - **Tables:** `serve-search` also writes `two_stop_trips` (one JSON document per trip, with a paired-day mask) and `two_stop_slots` (the numbers each flight flew under) in schema 1.3.0. `pipeline/src/flight_pipeline/two_stop.py` runs each connection through the one-stop matching and joins the two on the middle flight's day.
  - **Endpoints:** `/v1/two-stop/lookup?flights=…&date=…`, `/v1/two-stop/routes/{pair}` and `/v1/two-stop/airports` ([contract](../specs/010-multi-stop/contracts/api.md)). The one-stop endpoints are unchanged.
  - **On the page:** `web/src/search/TwoStop.tsx`, in "Find a trip" only. The explorer, the map and the offline copy stay one-stop.
- **Newer data (feature `011-more-data`).**
  - **Tables:** `serve` also writes `other_days` in schema 1.4.0: each one-stop trip's days that were scheduled but not counted, and those partly outside the data. A lookup with a date answers one of four states from it ([contract](../specs/011-more-data/contracts/api.md)).
  - **Test data:** tests use a fixed copy of example files in `shared/test-cases/showcase/`, so new data does not change them. The published files have their own checks (`web/tests/published/`, D53).

## Installed app and offline copy (Phase 2, feature `009-installable-app`)

The rules are in the [contract](../specs/009-installable-app/contracts/worker.md), the reasons in [ADR-0019](adr/0019-own-service-worker.md):
- **Build:** `web/build/pwa.ts` runs after the other build steps. It lists the files of the offline copy with their checksums (about 670 KB compressed: the page, the 12 example routes, the map's code), and bundles `web/src/sw/` into `sw.js` with that list.
- **In the browser:** `web/src/app/register.ts` registers the worker after the page has loaded. The worker saves all files or none. Online, pages still come from the site; the copy is used when the site is unreachable, fails, or is silent for 4 seconds.
- **Same build only:** data files are requested as `…json?v=<data version>`, so a page never reads saved data of another build. The worker answers such addresses from any build's copy: after a deploy, the new page works offline while the old worker still runs.
- **Offline answers:** when the browser reports no network, the API client answers `offline` at once instead of waiting for the service to wake. The page says what needs a connection.
- **Shared text:** the manifest's share entry posts to `share`. The worker answers on the device, keeps the text until the page has read it, and deletes it. Nothing is sent to the host.
- **Owner settings:** `SITE_DOMAIN`, `ANDROID_CERT_SHA256` and `OFFLINE_COPY` are repository variables ([guide](app-release.md)).

## Checks and delivery

| Workflow | Job | What it does |
|---|---|---|
| `pipeline` | `checks` | ruff, pyright, pytest, generated schema and types up to date |
| `web` | `web-checks` | Prettier, ESLint, `tsc`, Vitest, build with the data-copy and installed-app checks, size budgets (offline copy ≤ 800 KB compressed, first-view JS ≤ 150 KB gzip, map scripts ≤ 300 KB gzip, first-view data and each route file ≤ 150 KB gzip) |
| `web` | `web-browser` | Playwright e2e, visual, axe (WCAG 2.2 AA) and keyboard tests, in the pinned `mcr.microsoft.com/playwright:v1.65.0-noble` image |
| `web` | `web-lighthouse` | Lighthouse CI, median of 3 mobile runs: performance ≥ 0.90, accessibility 1.00, LCP ≤ 2.5 s, CLS ≤ 0.1 |
| `web` | `web-deploy` | On `main` only, after the three web jobs: build for `/travel-check/`, or for the domain's root once `SITE_DOMAIN` is set (with `VITE_API_BASE` from the variable `API_BASE`), deploy to GitHub Pages, smoke-check the live page, also offline |
| `api` | `api-checks` | ruff, pyright, pytest on a fixture database built from the public showcase files, OpenAPI and transfer-expectation files up to date, image build and probe |
| `api` | `api-deploy` | On `main` only (push or manual run), in two stages as the owner's secrets appear: with `DATA_REPO_TOKEN`, the private database and private image; with `RENDER_DEPLOY_HOOK` and `API_BASE` too, the Render deploy hook and the smoke check of the live API |

**Merge blocking** ([ADR-0015](adr/0015-static-hosting-github-pages.md)): a ruleset on `main` requires a pull request and the checks `checks`, `web-checks`, `web-browser`, `web-lighthouse` and (since feature 006) `api-checks`, and blocks force pushes and deletion. It was set up once with the GitHub CLI:

```bash
# Pages, deployed by GitHub Actions
gh api -X POST repos/chrisbarreras/travel-check/pages -f build_type=workflow

# Ruleset on main
gh api -X POST repos/chrisbarreras/travel-check/rulesets --input ruleset.json
```

The ruleset's JSON is in [specs/003-web-foundation/validation.md](../specs/003-web-foundation/validation.md).

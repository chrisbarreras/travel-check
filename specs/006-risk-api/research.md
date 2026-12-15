# Research: Risk API

**Feature**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md) · **Date**: 2026-11-28

Measurements were made on the owner's machine (16 logical CPUs, 15.4 GB RAM) against `data/derived/phase1/` from the Phase 1 run.

## R1. Precompute every interval, compute only the transfer-time rate on request

**Decision**: The pipeline precomputes every value the explorer shows for every built itinerary, including the paired bootstrap intervals behind faster alternatives and connecting options. The API computes only the rate at a requested transfer time, which is a count over stored daily data.

**Measured**:

| Quantity | Value |
|---|---|
| Built itineraries | 146,444 |
| Origin/destination pairs | 24,297 (252 origins, 7 hubs) |
| Largest route | 63 itineraries (LGA–LAX and LAX–LGA) |
| Faster-alternative candidate pairs (same route, departure within 180 min, at least 15 min shorter) | 245,859 |
| Connecting-option pairs (same inbound slot and destination) | 64,940 |
| One paired bootstrap (10,000 resamples, about 330 days) | 0.084 s |
| All intervals, single core | about 26,000 s, about 7.3 CPU-hours |
| All intervals, 16 workers | about 30 minutes |

Render's free web service has 0.1 CPU and 512 MB RAM ([compute plans](https://render.com/docs/compute-plans)). At 0.1 CPU, the largest route's intervals alone would take minutes on first request, against a 1-second target (SC-004).

**Rationale**:
- Precomputing meets the target on the free tier.
- It removes a cache, its invalidation, and concurrent-computation handling (constitution VI).
- The intervals are deterministic (seed plus pair key, `compare.paired_bootstrap`), so precomputed values equal what on-demand computation would give.

**Alternatives considered**:
- **Compute on first request and cache** (the feature description's proposal). It misses SC-004 on the free tier and adds state.
- **A faster bootstrap.** It is not needed once precomputed, and any change in the resampling would change published values.

## R2. What the API serves: precomputed route documents in one DuckDB file

**Decision**: The pipeline's new `serve` stage writes one DuckDB database file, `travelcheck.duckdb`. Its tables:
- `meta`: the data version, period, sources, measurements;
- `airports`: every airport the routes name;
- `routes`: one row per covered pair, with its counts and its complete route document. The document is the `RouteFile` model's canonical JSON bytes (`stable_bytes`), stored gzip-compressed.

The API looks up a route by its key and returns the stored bytes with `Content-Encoding: gzip`. An itinerary or transfer-time request decompresses and parses that one route.

**Rationale**:
- One point lookup per request, with no per-request assembly. That is fast at 0.1 CPU.
- The bytes served for a showcase route are the same canonical bytes as the published file, which makes FR-004 a byte comparison.
- DuckDB follows ADR-0003. The file is read-only, and its size is measured by the run (FR-003).

**Alternatives considered**:
- **Per-itinerary rows assembled per request.** More CPU per request and more code.
- **Parquet files queried per request.** Point lookups need row-group scans; a DuckDB table with a primary key is simpler.
- **SQLite.** It would also work, but it adds a second storage engine against ADR-0003.

**Size**: the estimate is about 6 KB of JSON per itinerary (the showcase average), so about 0.9 GB uncompressed and about 0.2 GB compressed. The run records the real figures (FR-003, T-measure). If the compressed file exceeds 1 GB, the plan is revisited before deployment.

## R3. Building every route in batches

**Decision**: The `serve` stage reuses the Phase 1 code path for every pair, in batches of origin airports (`[serve] batch_origins`, default 8):
1. `build_itineraries(..., od_pairs=batch)` gives daily matching.
2. The default-scenario classification gives daily outcomes and results.
3. `build_insights` gives the insights, including the paired intervals in parallel.
4. `assemble.showcase_itinerary` gives the route documents.

Within a batch, every route's documents are validated against `RouteFile` and written. The 12 showcase routes are then taken from the run's own output and compared with the committed `site-data/showcase/routes/*.json` byte for byte (FR-004).

**Rationale**:
- No second implementation of any statistic.
- The Phase 1 `_write_itinerary_days` notes that the full year's daily matching for every itinerary is too large to keep in memory at once. Batching by origin bounds memory; at about 44 million connecting days in all, eight origins average about 1.4 million rows.
- Every batch's itineraries must equal the full build's for those pairs, the same check Phase 1 makes.

**Showcase routes** (revised in review round 1): a showcase file shows at most 12 of a route's itineraries; the route's document lists every one. The stage checks that every itinerary, comparison and disruption note of the file is identical in the document. The explorer shows the file at once and then adds the document's other itineraries, so they can be opened too.

**Showcase comparisons**: the curated comparisons (`RouteFile.comparisons`) exist only for the 12 showcase routes. Every other route has an empty list, which the model already allows. The explorer shows curated comparisons only on the landing view.

**Insufficient data**: itineraries with fewer than 30 paired days are included, with `status = "insufficient_data"`, their counts, and no comparisons (FR-007), as in Phase 1.

## R4. Data version

**Decision**: The data version is four values the Phase 1 `manifest.json` already publishes: `code_version`, `git_commit` (added in review round 1, so a fix without a version bump still changes the version), `config_sha256` and `notes_sha256`. Every API response carries them as `data_version`. The explorer accepts API data only when they equal those in its loaded static `manifest.json` (FR-012).

**Rationale**: these are exactly the identities that change the data, as the Phase 1 manifest defines them. Equal versions mean equal definitions, assumptions and period.

**Consequence**: deploying new data means publishing the static files and the API database from the same run. A mismatch shows "unavailable" for non-showcase routes, which is honest, and it never mixes builds.

## R5. API framework, packaging and contract

**Decision**:
- **Framework**: FastAPI with uvicorn (ADR-0002), in a new uv project, `api/`, that depends on the `flight-pipeline` package by path. The response models are the pipeline's Pydantic models (`RouteFile`, `ShowcaseItinerary`, `AirportInfo`), wrapped in small envelope models defined in `flight_pipeline.api_models` (constitution IV: Pydantic models remain the single definition).
- **Shared calculation**: the transfer-time rate calls `flight_pipeline.showcase.slider.recompute`, which already runs `shared/test-cases/slack-feasibility.json` in the pipeline tests. The API tests run the same file (FR-006).
- **Versions**: each dependency is pinned to the newest release at least 14 days old when the lockfile is created, via uv's `exclude-newer`. On 2026-11-28 that excluded FastAPI 0.165.0 (released 2026-11-18) and uvicorn 0.55.0 (released 2026-11-28); uvicorn 0.54.0 is already in the pipeline lockfile.
- **Generated types** (*revised during implementation*): the API's response models are added to the models that `flight-pipeline schemas` already turns into `shared/schemas/showcase.schema.json` and `shared/types/showcase.ts`, using the same pinned `json-schema-to-typescript`. The explorer imports them from `@contract`, as it does today, and the existing CI check fails when they are stale (FR-019). `openapi-typescript` 7.13.0 was planned but declares `typescript@^5` as a peer dependency, while the web app uses TypeScript 6. One generator over one schema is simpler than forcing the peer.
- **OpenAPI document**: `api/scripts/openapi.py` writes `shared/schemas/api.openapi.json` from the app without a running server. It is the published description of the endpoints, and the contract tests use it. CI fails when it is stale. It is built from the same Pydantic models as the generated types.

**Alternatives considered**: a separate model package. Rejected: the pipeline already owns the models, and the API is read-only over the pipeline's output.

## R6. Endpoints

| Method and path | Returns |
|---|---|
| `GET /v1/health` | readiness and the data version |
| `GET /v1/routes` | every covered route: id, origin, dest, itinerary count; with the data version and period |
| `GET /v1/routes/{route_id}` | the route document plus the airports it names; 404 with `reverse_covered` when only B–A exists |
| `GET /v1/routes/{route_id}/itineraries/{itinerary_id}` | one itinerary |
| `GET /v1/routes/{route_id}/itineraries/{itinerary_id}/rate?transfer=N` | the rate at transfer time N, with counts, sample, period and definition key |

The full contract is in [contracts/api.md](contracts/api.md). Route ids are `ORIGIN-DEST` with 3-character codes, as in Phase 1.

**No bulk export** (FR-011): the API has no endpoint that returns more than one route document. `/v1/routes` lists identities and counts only.

## R7. Request limit

**Decision**:
- **Route documents**: a per-client token bucket allowing 30 route-document requests a minute and 600 an hour. Itinerary and rate requests have their own, more generous limits: 120 a minute.
- **Client identity**: the client is identified by the last address in `X-Forwarded-For`, the one the host's proxy appends (earlier entries are client-supplied; review round 1), or else the socket address. Itinerary and rate requests also have an hourly cap of 3,000, so the whole set of itineraries takes one client over 48 hours (review round 2).
- **Over the limit**: `429 Too Many Requests` with `Retry-After`.
- **Restarts**: the buckets are in memory, and the free tier sleeps after 15 idle minutes, which resets them. A client that pauses 15 minutes after each 20-minute burst of 600 documents needs about 24.3 hours for every route, so SC-007 still holds, narrowly. A persisted start would widen it if spin-down rules change (review round 5).
- **Client address on Render** (found live, 2026-12-15): with the last `X-Forwarded-For` entry as the client, 45 quick route requests from one address all succeeded, so that entry varies per request on Render. The address is now configurable: `TRAVELCHECK_CLIENT_HEADER` (a header the host's edge sets and overwrites) or `TRAVELCHECK_FORWARDED_HOPS` (the entry that many places from the right). A temporary hidden endpoint showed what Render sends: `X-Forwarded-For` is `<anything the client sent>, <client>, <Cloudflare edge, varies>, <Render internal, rotates>`. `CF-Connecting-IP` and `True-Client-IP` hold the client; Cloudflare overwrites a forged `True-Client-IP` and refuses a forged `CF-Connecting-IP` (error 1000). **Decision:** `TRAVELCHECK_CLIENT_HEADER=cf-connecting-ip`, set in the image and in Render's environment; the endpoint was then removed.

**Rationale**:
- Normal explorer use is one route document per route visited.
- Reading all 24,297 routes at 600 an hour takes at least 40 hours, which meets SC-007 (at least 24 hours).
- The limit is held in memory. A restart resets it, which is acceptable for a deterrent (spec Assumptions).

**Alternatives considered**: an API key. Rejected: a key embedded in a public web page protects nothing.

## R8. Private derived data and deployment

**Decision**:
- **Private storage**: the API database is uploaded by the owner to a release of a new **private** GitHub repository, `chrisbarreras/travel-check-data`. The public repository commits only its checksum and size, in `api/data.lock.json`.
- **Image build**: on a merge to `main`, a GitHub Actions job:
  1. downloads the database with a fine-grained read-only token (secret `DATA_REPO_TOKEN`);
  2. verifies the checksum;
  3. builds the API image with the database inside;
  4. pushes it to the GitHub Container Registry as a **private** package.
- **Deploy**: the job triggers the Render service's deploy hook (secret `RENDER_DEPLOY_HOOK`). Render pulls the private image with registry credentials stored in Render.
- **Post-deploy check**: a smoke check confirms `/v1/health` and the routes for one showcase and one non-showcase route, with the expected data version (FR-021).

**Rationale**:
- The dataset never enters the public repository or a public image (FR-020, SC-007).
- CI, not Render, builds the image, so the image is tested before it is deployed.
- A private release and a private package cost nothing.

**Owner steps (one time)**, listed in [quickstart.md](quickstart.md):
- create the private data repository;
- create the read token;
- create the Render account and service from the image;
- add the two secrets.

They need the owner's accounts, so they are the feature's only blocking dependency. The code, tests and CI are built and verified before them. The deploy job is skipped, with a notice, until the secrets exist.

**Alternatives considered**:
- **Render builds from the repository.** The Docker build would need the data token as a build secret on Render, and the image would not be tested in CI first.
- **Committing the database with Git LFS.** It would be public.

## R9. Explorer: API source with the static fallback

**Decision**: The data-access module gains `apiSource(apiBase)` and a combining source, `routedSource(staticSource, apiSource)`:
- **Index, landing and manifest**: always from the static files.
- **`getRoute(id)`, showcase route**: from the static files, at once (FR-016). *Revised in review round 1:* the API's document, which lists every itinerary of the route, is then fetched (`getFullRoute`), and the itineraries the file leaves out are added when every shown value agrees.
- **`getRoute(id)`, any other well-formed id**:
  - from the API, validated with the same generated validators;
  - its `data_version` is checked against the index (FR-012);
  - its airports are merged with the index's airports for the map and labels.

**Selection**: `selection/url.ts` currently replaces any route not in `index.routes` with the landing route. It changes to accept any well-formed `AAA-BBB` id, and the source decides whether it exists. An unknown pair gives the "not covered" message (FR-018).

**Waking logic** (FR-017):
1. The first API request goes out with an 8-second timeout. After 1 second without an answer (revised in review round 1), the page shows "Waking the data service, this can take up to a minute" in a polite live region.
2. It retries every 5 seconds, until 90 seconds have passed since the first request.
3. Then, or on a 500, 429 or invalid answer, it shows "This route is unavailable right now" with a Retry button and a link to the showcase. 502, 503 and 504, which a waking host answers, count as waking until the limit.

A 404 is answered at once, either "not covered" or "covered only in the other direction" with a link.

**API base**: a build-time variable, `VITE_API_BASE`. When it is unset (tests, and before deployment), only the static source is used, and non-showcase routes say the data service is not configured.

**Slider**: stays in the browser, from the daily data in the route document, so it never waits on the service. The API's rate endpoint serves later features, and it is cross-checked against the browser (SC-003).

## R10. Tests without the private dataset

**Decision**:
- **Fixture database**: `api/tests/fixtures/` holds a database built by the `serve` stage's writer from the committed showcase files plus a small synthetic route, so the tests need neither raw data nor the private dataset. It covers:
  - insufficient data;
  - one itinerary;
  - the reverse-direction case;
  - the largest itinerary count in the fixture.
- **Coverage**:
  - pytest with the FastAPI test client covers endpoints, errors, rate limits, CORS and the shared test cases;
  - a contract test checks every response against the generated JSON Schema;
  - the pipeline's `serve` stage is tested end to end on the existing pipeline fixtures.
- **Browser tests** (constitution II, deterministic, no network): Playwright's request routing stands in for the API. It is fed responses from the fixture database, dumped to JSON at build time, and covers waking, timeout, 404, 429 and version mismatch.
- **Cross-check (SC-003)**: a pipeline test computes rates with `slider.recompute`. The web unit tests compute them with `slackRate` over the same daily series, for every fixture itinerary at 5 transfer times. Both compare against a generated expectations file.

## R11. Performance target

**Decision**: SC-004 is checked by a benchmark test that runs against the full database on the owner's machine with the CPU limited to one core (`FLIGHT_PIPELINE_THREADS=1`, uvicorn single worker). The test requests all routes and records the 95th-percentile and maximum latency. After deploy, the smoke check records response times against the live service. A 0.1-CPU host is expected to be about 10 times slower than one core, so the local 95th percentile must be at most 100 ms.

**Rationale**: the free tier cannot be benchmarked deterministically in CI. One core, divided by ten, is a conservative stand-in.

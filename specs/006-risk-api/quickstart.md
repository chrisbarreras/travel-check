# Quickstart: Risk API

**Feature**: [spec.md](spec.md) · **Contracts**: [contracts/api.md](contracts/api.md), [contracts/data-access.md](contracts/data-access.md)

## 1. Build the API database (owner's machine, full data)

Requires the Phase 1 derived data. `uv run flight-pipeline run` downloads the sources, builds it and ends with `serve`; add `--no-acquire` when the raw files are already in place.

```bash
cd pipeline
uv run flight-pipeline serve            # every route; writes data/derived/phase1/api/travelcheck.duckdb
uv run flight-pipeline serve --check    # rebuilds into a temporary file and compares byte for byte
```

**Expected**:
- The stage reports itineraries, routes, the largest route and its size, and the duration.
- `data/derived/phase1/serve_manifest.json` records them (FR-003).
- The 12 showcase routes equal the committed files (FR-004).
- `serve --check` reports no differences. `run` ends with `serve`, so a full run rebuilds the database too.

## 2. Run the API locally

```bash
cd api
uv sync
uv run pytest                                     # fixture database, no network
uv run ruff check . && uv run pyright
TRAVELCHECK_DB=../data/derived/phase1/api/travelcheck.duckdb uv run uvicorn --factory travelcheck_api.app:create_app --port 8000
curl -s localhost:8000/v1/health
curl -s localhost:8000/v1/routes/LIT-LGA | head -c 300
curl -s "localhost:8000/v1/routes/LIT-LGA/itineraries/<id>/rate?transfer=45"
```

**Expected**: health is `ok` with the data version; route, itinerary and rate responses match [contracts/api.md](contracts/api.md); `/v1/routes/LGA-LIT` gives `reverse_covered` if only LIT–LGA exists.

## 3. Benchmark (SC-004)

```bash
cd api
uv run python scripts/benchmark.py ../data/derived/phase1/api/travelcheck.duckdb   # one DuckDB thread
```

**Expected**: on one core, a 95th percentile of at most 100 ms over every route, the largest route included (research R11).

## 4. Generated contract

```bash
cd api && uv run python scripts/openapi.py --check   # shared/schemas/api.openapi.json is current
cd pipeline && uv run flight-pipeline schemas --check   # schema and TypeScript types, API models included
```

## 5. Explorer against a local API

```bash
cd web
VITE_API_BASE=http://localhost:8000 npm run dev
```

Open `http://localhost:5173/?route=<a non-showcase route>`. With the API stopped, the waking message appears, then "unavailable" after 90 s. A showcase route opens at once either way.

## 6. One-time owner setup for deployment (blocking only the deploy job)

1. Create a **private** repository, `chrisbarreras/travel-check-data`, with one commit (a README), since a release needs one. *Done 2026-11-30.*
2. Run `uv run python scripts/publish_data.py` from `api/`. It uses `gh` to upload `travelcheck.duckdb` as an asset of a release tagged with the data version, then writes `api/data.lock.json`. Commit that file. *Done 2026-11-30.*
3. Create a fine-grained token with read access to that repository's contents. Add it to `travel-check` as the Actions secret `DATA_REPO_TOKEN`. Then run the `api` workflow on `main` (Actions, Run workflow): it builds the private image and pushes it to `ghcr.io/chrisbarreras/travel-check-api`, and skips the Render steps with a notice.
4. Create a Render account (free) and a **Web Service from an existing image**:
   - image `ghcr.io/chrisbarreras/travel-check-api:latest`;
   - registry credential: a GitHub classic token with only `read:packages`;
   - instance type **Free**;
   - health check path `/v1/health`.
5. Copy the service's deploy hook URL into the Actions secret `RENDER_DEPLOY_HOOK`. Copy its address (`https://<name>.onrender.com`) into the Actions variable `API_BASE`, which the web build uses as `VITE_API_BASE`. Run the `api` workflow again (deploy and smoke check), then the `web` workflow (the site, built with the API's address).
6. Check that the package `travel-check-api` is **private** (GitHub, Packages). The deploy job also fails if it is not.

Until step 3 is done, the `api-deploy` job is skipped with a notice; until step 5, it only pushes the image. The live explorer keeps working from the static files throughout.

## 7. After deploy

The `api-deploy` job runs `scripts/smoke.py` against the live service. It checks health, one showcase route and one non-showcase route, with the data version from `api/data.lock.json`, and records response times (FR-021, SC-008).

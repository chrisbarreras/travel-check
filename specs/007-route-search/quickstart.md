# Quickstart: Route Search

**Feature**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Commands run from the repository root unless stated. Python commands use `uv run` in `pipeline/` or `api/`.

## 1. Automated checks (every change)

```sh
cd pipeline && uv run pytest -q && uv run ruff check . && uv run pyright
cd api && uv run pytest -q && uv run ruff check . && uv run pyright && uv run python scripts/openapi.py --check
cd pipeline && uv run flight-pipeline schemas --check        # TypeScript types and JSON Schemas are current
cd web && npm run lint && npm run typecheck && npm test && npm run build
cd web && npx playwright test                              # e2e, keyboard, a11y, visual (Docker for visual)
```

Expected: all green.

| Check | Proves |
|---|---|
| `pipeline/tests/test_serve_search.py` | the search tables equal their documents, and the masks are right |
| `api/tests/test_lookup.py` | every lookup outcome |
| `web/tests/unit/parse-trip.test.ts` | the 10 or more text fixtures (SC-005) |
| `web/tests/e2e/search.spec.ts` | browse, paste, `/check`, waking and the showcase fallback, with request routing and no network |

## 2. Build the search tables on the full data (once, locally)

1. Check that the local database is the published one. Its sha256 must equal `api/data.lock.json` `database_sha256`:

   ```sh
   sha256sum data/derived/phase1/api/travelcheck.duckdb
   ```

2. Add the search tables. This takes minutes, not the hours of a full `serve`:

   ```sh
   cd pipeline && uv run flight-pipeline serve-search
   ```

   Expected: the measurements report the table row counts, as `measurements` in `api/data.lock.json` gives them for the published data:
   - `flight_numbers` = `search_flight_numbers`;
   - `search_itineraries` = `search_itineraries`;
   - `flight_slots` ≈ 0.3 million or fewer;
   - the file grows by at most 60 MB.

   The data version is unchanged.

3. Run the full validation:

   ```sh
   uv run flight-pipeline serve-search --validate
   ```

   Expected: no problems. Every itinerary's search row equals its document.

4. Run the benchmark (SC-004):

   ```sh
   cd api && uv run python scripts/benchmark.py ../data/derived/phase1/api/travelcheck.duckdb
   ```

   Expected: route, airports and lookup 95th percentiles of at most 100 ms on one thread. Record them in `validation.md`.

5. Check the coverage claim (SC-002):

   ```sh
   cd api && uv run python scripts/lookup_coverage.py ../data/derived/phase1/api/travelcheck.duckdb
   ```

   Expected: for each itinerary, the lookup of its most common inbound and outbound numbers finds it. Record the result.

## 3. Publish and deploy

1. From `api/`, run `uv run python scripts/publish_data.py`. It uploads the database to the private data repository under a new release tag, which now ends in the content digest because the data version is unchanged. It then writes `api/data.lock.json`. Commit that file in the feature's pull request.
2. After the merge, `api-deploy` downloads the database, checks its sha256, builds and pushes the private image, triggers Render and runs `smoke.py`. `smoke.py` now also checks:
   - `/v1/airports`;
   - a found lookup;
   - a not-found lookup.
3. `web-deploy` publishes the site with `check/index.html`.

Expected:
- `https://chrisbarreras.github.io/travel-check/check?flights=DL988,DL1497` loads the app and runs the lookup.
- `/v1/lookup?flights=DL988` answers with JSON.

## 4. Scenarios to see by hand (optional; all are covered by the automated tests)

| Scenario | Expected |
|---|---|
| Type "Little" in "From" | Little Rock (LIT) is offered |
| LIT → LGA | every covered itinerary, the most reliable first |
| Paste "DL 988 … DL1497 Mar 14, 2025" | reads both flights and the date, and opens the itinerary with that day's outcome |
| Same with "Mar 14, 2026" | "History for March 2025" beside the full-period result |
| Paste a codeshare number such as "AF 3584" | "not in the U.S. on-time data" with the reasons, and no rate |
| Block the API in devtools | waking, then unavailable with Retry. The example routes remain searchable |

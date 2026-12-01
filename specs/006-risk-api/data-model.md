# Data Model: Risk API

**Feature**: [spec.md](spec.md) · **Research**: [research.md](research.md)

Every shape here is a Pydantic model in the pipeline package (constitution IV, ADR-0007). The models are added to the published schema, so `flight-pipeline schemas` generates their TypeScript types into `shared/types/showcase.ts` (research R5). Phase 1 models are reused unchanged: `RouteFile`, `ShowcaseItinerary`, `Rate`, `DataPeriod`, `AirportInfo`.

## API envelope models (`flight_pipeline/api_models.py`)

### DataVersion

| Field | Type | Rule |
|---|---|---|
| `code_version` | str | equals `manifest.json` `code_version` of the same run |
| `git_commit` | str | equals `manifest.json` `git_commit`: the commit the data was built from, so a fix without a version bump still changes the version (review round 1). `serve` refuses showcase files published at another commit |
| `config_sha256` | str, 64 hex characters | equals `manifest.json` `config_sha256` |
| `notes_sha256` | str, 64 hex characters | equals `manifest.json` `notes_sha256` |

Two versions are equal only when all four fields are equal (research R4).

### Health

| Field | Type | Rule |
|---|---|---|
| `status` | `"ok"` | only returned once the database is open and its `meta` row read |
| `data_version` | DataVersion | |
| `built_at` | str (ISO 8601, UTC) | from the run's manifest |
| `image_commit` | str | the commit the image was built from (build argument `GIT_COMMIT`), or `unknown` |

### CoveredRoute

| Field | Type | Rule |
|---|---|---|
| `route_id` | str | `^[A-Z0-9]{3}-[A-Z0-9]{3}$`, origin before dest |
| `origin`, `dest` | Iata | origin ≠ dest |
| `itinerary_count` | int ≥ 1 | itineraries in the route document |
| `showcase` | bool | true for the 12 showcase routes |

### RouteList

| Field | Type | Rule |
|---|---|---|
| `data_version` | DataVersion | |
| `period` | DataPeriod | |
| `routes` | list[CoveredRoute] | sorted by `route_id`, unique |

### ApiRoute

| Field | Type | Rule |
|---|---|---|
| `data_version` | DataVersion | |
| `route` | RouteFile | for a showcase route, identical to the committed file (FR-004) |
| `airports` | list[AirportInfo] | exactly the origin, dest and every hub of `route.itineraries`, sorted by code |

### ApiItinerary

| Field | Type | Rule |
|---|---|---|
| `data_version` | DataVersion | |
| `route_id` | str | |
| `period` | DataPeriod | |
| `itinerary` | ShowcaseItinerary | the same object as in the route document |

### TransferRate

| Field | Type | Rule |
|---|---|---|
| `data_version` | DataVersion | |
| `route_id`, `itinerary_id` | str | |
| `transfer_min` | int | whole minutes in `[0, 240]`: from zero to the maximum layover (`itineraries.max_layover_min`). The explorer's slider range (15–120 in steps of 5) lies inside it |
| `boarding_cutoff_min` | int | from the assumptions |
| `paired_days` | int ≥ 0 | the sample |
| `count_feasible` | int ≥ 0 | ≤ `paired_days` |
| `status` | `"ok"` or `"insufficient_data"` | `"insufficient_data"` when `paired_days` < `min_sample_days` |
| `rate` | float in [0, 1] or null | null exactly when status is `"insufficient_data"` (FR-007) |
| `period` | DataPeriod | |
| `definition_key` | `"connection_feasibility"` | refers to the published definition |

The rule is `slider.recompute`: a day is feasible when its slack ≥ transfer + cutoff; cancelled and diverted days are never feasible. It is identical to `shared/test-cases/slack-feasibility.json` (FR-006).

### ApiError

| Field | Type | Rule |
|---|---|---|
| `error` | `"not_covered"`, `"reverse_covered"`, `"bad_request"`, `"not_found"` or `"too_many_requests"` or `"starting"` | |
| `message` | str | plain words, shown as is by the explorer |
| `reverse_route_id` | str or null | set only for `"reverse_covered"` |
| `retry_after_s` | int or null | set only for `"too_many_requests"`, equal to the `Retry-After` header |

## Database file (`travelcheck.duckdb`, written by the `serve` stage)

Read-only at run time. The schema version is stored in `meta`.

| Table | Columns | Key | Notes |
|---|---|---|---|
| `meta` | `schema_version`, `document` (the `ServeMeta` JSON: data version, built time, period, assumptions, measurements) | one row | `measurements` holds the itinerary, route and day counts, the largest route and its size, and the stage duration (FR-003). The serve manifest adds the database's checksums, the checksum of every derived input the stage read, and the pinned source files |
| `airports` | `code`, `name`, `city`, `lat`, `lon` | `code` | every origin, hub and destination of a covered route |
| `routes` | `route_id`, `origin`, `dest`, `itinerary_count`, `showcase`, `hubs` (list), `document_gz` (BLOB), `document_bytes` (int), `document_sha256` | `route_id` | `document_gz` is gzip, with a fixed mtime of 0, of `stable_bytes(ApiRoute)`: the complete response, so the API returns it as it is |

The `meta` table holds one row: `schema_version` and the `ServeMeta` JSON document (data version, built time, period, measurements).

**Reproducibility**: a DuckDB file's own bytes are not guaranteed to repeat between writes. Reproducibility is therefore checked on a **content digest**: a sha256 over the meta document without its run time and duration, the airports, and each route's id and document digest, in key order (`serve.content_digest`). The file's sha256 only checks a download.

**Validation** (the stage checks every document, with the contract's sample and margin rules, after writing; the API re-checks a sample at startup):
- every `document_gz` decompresses to a valid `RouteFile` whose `route_id` matches;
- `itinerary_count` equals the document's itinerary count;
- every hub and endpoint is in `airports`;
- every itinerary, comparison and disruption note of the 12 committed showcase files is identical in their documents (checked by the `serve` stage, which has the committed files).

The API's startup check reads `meta` and validates a sample: the 12 showcase routes' and the largest route's documents, their counts, airports and data version. It cannot repeat the comparison with the committed files, which are not in the image, and it refuses to report healthy if any check fails.

## Manifest additions (`data/derived/phase1/serve_manifest.json`, `api/data.lock.json`)

| File | Committed | Fields |
|---|---|---|
| `serve_manifest.json` | no (derived) | the `meta` row plus `database_sha256` and `database_bytes` |
| `api/data.lock.json` | yes | `database_sha256`, `database_bytes`, `release_tag`, `data_version`, `measurements`: what the deploy job downloads and checks (FR-020) |

## Configuration additions (`config/phase1.toml`)

| Key | Type | Value | Rule |
|---|---|---|---|
| `[serve] batch_origins` | int | 8 | ≥ 1; the number of origin airports per batch (research R3) |
| `[serve] max_database_mb` | int | 1024 | the stage fails above it (research R2) |

## Explorer additions (`web/src/data/`)

| Name | What it is |
|---|---|
| `apiSource(apiBase, fetchImpl, clock)` | a `DataSource` reading `ApiRoute` documents from the API, with the waking logic (research R9) |
| `routedSource(staticSource, apiSource)` | showcase routes from static, other routes from the API; one interface for the explorer |
| `RouteLoad` state | `loading`, `waking`, `ready`, `not_covered`, `reverse_covered(route)`, `unavailable` or `version_mismatch`: what the explorer renders |
| `isRouteId(text)` | `^[A-Z0-9]{3}-[A-Z0-9]{3}$` with origin ≠ dest; replaces "is in `index.routes`" in `selection/url.ts` |

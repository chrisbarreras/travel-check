# Contract: Travel Check API v1

**Feature**: [../spec.md](../spec.md) · **Models**: [../data-model.md](../data-model.md)

The API is read-only. Every response is JSON in UTF-8. The machine-readable contract is the OpenAPI document that FastAPI generates from the models. It is committed as `shared/schemas/api.openapi.json`. The TypeScript types of its response models are generated into `shared/types/showcase.ts` with the other published models (research R5). CI fails when either is stale.

## Common rules

| Rule | Detail |
|---|---|
| Base path | `/v1` |
| Data version | every successful body carries `data_version`. The header `X-Data-Version: <code_version>+<git_commit[:12]>+<config_sha256[:12]>+<notes_sha256[:12]>` is set on every response, errors included |
| Compression | route documents are sent as stored, with `Content-Encoding: gzip` when the client accepts gzip (`gzip;q=0` refuses it), otherwise decompressed. The two representations have different ETags |
| Caching | `Cache-Control: public, max-age=3600` with an `ETag` of the document's sha256 on route and itinerary responses; `no-store` on health and errors |
| CORS | `GET` allowed from the configured origins only: `https://chrisbarreras.github.io` and, in development, `http://localhost:5173` and `http://localhost:4173`. Any other origin gets no CORS headers |
| Rate limit | per client: route documents 30 a minute and 600 an hour; itinerary and rate requests 120 a minute and 3,000 an hour. Above the limit: `429` with `Retry-After` and `ApiError` `too_many_requests`. The client is the last `X-Forwarded-For` entry, the one the host's proxy appends; earlier entries are client-supplied and ignored |
| Errors | always an `ApiError` body. Status codes: `400` (`bad_request`), `404` (`not_covered`, `reverse_covered`, `not_found`), `429`, `503` (`starting`) |
| Methods | `GET` and `HEAD` only; anything else gets `405` |

## Endpoints

### `GET /v1/health`

| Status | Body |
|---|---|
| 200 | `Health`, once the database has passed its startup checks. It includes `image_commit`, the commit the running image was built from, which the post-deploy check waits for |
| 503 | `ApiError` `starting`, while starting or if a startup check failed |

### `GET /v1/routes`

| Status | Body |
|---|---|
| 200 | `RouteList`: identities and counts only, never documents (FR-011) |

### `GET /v1/routes/{route_id}`

| Case | Status | Body |
|---|---|---|
| Covered | 200 | `ApiRoute` |
| `route_id` not `AAA-BBB`, or origin = dest | 400 | `bad_request`, "Route ids look like LIT-LGA: two airport codes joined by a hyphen." |
| Only `BBB-AAA` covered | 404 | `reverse_covered`, with `reverse_route_id` |
| Neither direction | 404 | `not_covered`, "No one-stop itinerary on this route is covered in the data period (November 2025 to October 2026)." The period comes from `meta` |

Ids are matched after upper-casing; the canonical id is upper-case.

### `GET /v1/routes/{route_id}/itineraries/{itinerary_id}`

| Case | Status | Body |
|---|---|---|
| Found | 200 | `ApiItinerary` |
| Route errors | as above | |
| Itinerary not on that route | 404 | `not_found`. Another itinerary's data is never returned |

### `GET /v1/routes/{route_id}/itineraries/{itinerary_id}/rate?transfer=N`

| Case | Status | Body |
|---|---|---|
| `N` one to three ASCII digits, in `[0, 240]` | 200 | `TransferRate` |
| `N` missing, not an integer, or out of range | 400 | `bad_request`, naming the allowed range |
| Route or itinerary errors | as above | |

## Guarantees (tested)

1. For each of the 12 showcase routes, every itinerary of `site-data/showcase/routes/<id>.json` serializes to the same bytes in `ApiRoute.route`, and its comparisons and disruption notes are identical. `ApiRoute.route` lists every built itinerary of the route, so it may hold more (FR-004, SC-002; revised in review round 1).
2. `TransferRate` equals `slider.recompute` over the itinerary's `daily` series, and both pass every case in `shared/test-cases/slack-feasibility.json` (FR-006).
3. Every `Rate`-bearing value has a definition key, sample and period; `insufficient_data` never has a rate (FR-007).
4. The same request against the same database always gives the same bytes (FR-009).
5. No endpoint returns more than one route document (FR-011).

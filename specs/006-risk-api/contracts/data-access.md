# Contract: Explorer data access with the API (extends specs/003 contracts/data-access.md)

**Feature**: [../spec.md](../spec.md) · **Research**: [../research.md](../research.md) R9

## Sources

| Source | Reads | Used when |
|---|---|---|
| `staticSource(base)` | `index.json`, `landing.json`, `manifest.json`, the showcase routes | always: index, landing, manifest and showcase routes |
| `apiRouteLoader(apiBase, expected)` | `GET /v1/routes/{id}` | for a route id not in `index.routes`, when `VITE_API_BASE` is set (browser tests set `window.__travelCheckApiBase` to a stand-in) |
| `routedSource(static, api)` | the combination above, behind the existing `DataSource` interface | in production |
| `memorySource(files)` | in-memory files, as before, plus optional API documents keyed `api/routes/<id>.json` | in tests |

## `getRoute(id)` results

`getRoute` returns a `RouteLoad`, which the explorer renders as follows.

| `RouteLoad` | When | The explorer shows |
|---|---|---|
| `ready(route, airports)` | showcase route from static, or API route validated and version-matched | the route, as for a showcase route |
| `waking` | no answer within 1 s (SC-005), or an attempt timed out (8 s) or failed with a network error, and less than 90 s have passed | "Waking the data service, this can take up to a minute", in a polite live region; retries every 5 s |
| `unavailable` | 90 s passed, a 500, 429 or other error response, or the response failed validation. 502, 503 and 504 are what a waking host answers, so they count as waking until 90 s have passed | "This route is unavailable right now", with a Retry button and "Back to the example" |
| `version_mismatch` | the API's `data_version` ≠ the static `manifest.json` values | the same as `unavailable` (no mixing of builds, FR-012) |
| `not_covered` | 404 `not_covered`, or a malformed route id in the address (upper-cased first) | "No one-stop itinerary on this route is covered in the data period (…)" with "Back to the example" |
| `examples_only` | `VITE_API_BASE` unset, for a well-formed id outside the showcase | "Only the example routes are available here" with "Back to the example": without a service the site cannot say whether the route is covered (review round 4) |
| `reverse_covered(other)` | 404 `reverse_covered` | "Only the other direction has covered one-stop itineraries" with a link to `?route=<other>` |

## Guarantees

1. A showcase route never waits for the API. Once shown, no value of it changes. When the API answers with the same data version and a document that agrees with every shown itinerary, the list gains the itineraries the file leaves out (`getFullRoute`, FR-004, FR-016).
2. No number from the API is rendered before validation against the generated validator and the version check.
3. A well-formed route id in the address is kept as it is. An unknown id is no longer silently replaced by the landing route (FR-018).
4. All waking and error messages are announced to screen readers and are reachable by keyboard (FR-023).
5. Timers and fetch are injected, so tests drive waking and timeouts deterministically.

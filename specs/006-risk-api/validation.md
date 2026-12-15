# Validation: Risk API

Results on 2026-11-28 and 29 for the success criteria in [spec.md](spec.md). The full-data runs were on the owner's machine (16 logical CPUs, 15.4 GB RAM).

## The full-data run (T018, FR-001 to FR-004)

The published showcase files' commit was `c3ce1fc`, so `flight-pipeline publish` and then `flight-pipeline serve` ran at that commit.

| Measurement | Value |
|---|---|
| Itineraries served | 146,444 (every built itinerary) |
| Routes (origin/destination pairs) | 24,297 |
| Paired days | 44,078,513 |
| Batches | 32, of 8 origins each |
| Largest batch | 2,439,766 paired days |
| Largest route | LAX-LGA: 63 itineraries, 373,506 bytes uncompressed |
| Route documents, uncompressed | 837,029,746 bytes |
| Database | 249,573,376 bytes (238 MB), sha256 `d10997cf…0dc6` |
| Content digest | `71abb05d1825568ef25575b3693c948f98d189a807dff3a136dc6fd0a0a11de3` |
| Duration | 5,535 s (92 min). The first full run, before review round 1, took 5,946 s |
| Showcase routes | all 12. Every itinerary, comparison and disruption note of each committed file is identical in its document (the stage fails otherwise) |

These values are in `api/data.lock.json`, with the data version: code `0.1.0`, commit `c3ce1fc`, and the configuration and notes checksums. The lock also records the sha256 of every derived input the stage read.

**Reproducibility (SC-006).** `flight-pipeline serve --check` rebuilt the whole database into a temporary file, in another 5,414 s. It reported "API database reproduced: same content digest".

**Batching.** A test runs the stage on the synthetic year with one origin per batch and with all origins in one batch. Every route's document and the airports are identical (review round 4).

**A fix after the run.** The `--check` run overwrote `serve_manifest.json` with its temporary copy's values. That was fixed afterwards (`--check` no longer writes the manifest, and a test checks it), and the manifest was restored from the real database: its sha256 and content digest equal the lock's. The fix changes only that manifest write, not the database. Because pipeline code changed after `c3ce1fc`, the next `serve` will ask for the showcase files to be republished first, which is the intended guard.

## Success criteria

| Criterion | Result |
|---|---|
| SC-001: every built itinerary by address | Pass on the fixtures. Component and e2e tests open a non-showcase route and an itinerary that only the API's list of a showcase route has. The full run served all 146,444 itineraries |
| SC-002: showcase values | Pass. The stage checked all 12 routes on the full data, and the API tests check them on the fixture |
| SC-003: browser and service agree | Pass. 20 routes × 5 transfer times = 770 cases written by the API's code; the browser's `slackRate` reproduces every one. Both pass all shared slack-feasibility cases |
| SC-004: response time | Pass. All 24,297 route documents in-process on the full database, with one DuckDB thread: median 7.7 ms, 95th percentile 9.2 ms, maximum 35.3 ms (DTW-OMA). The local limit is 100 ms for the 1-second target at 0.1 CPU (research R11). The live service is measured after deployment (T046) |
| SC-005: fallback speed | Pass. Showcase routes come from the static files, and the budgets hold: first-view scripts 99.0 KB gzip (limit 150), map 279.4 KB (limit 300). Lighthouse passes in CI. The waking message appears after 1 s without an answer (unit, e2e and axe tests) |
| SC-006: reproducible | Pass (above) |
| SC-007: no quick bulk copy | Pass. **Live on Render (2026-12-15):** 45 quick route requests from one address gave 30 × 200 and 15 × 429 with `Retry-After`; a forged `X-Forwarded-For` was still refused, and health and the route list still answered. (Before the client-address fix, all 45 succeeded.) Simulated one client at the limits: every route document takes over 24 hours, every itinerary over 48. Neither the repository nor its history contains derived data (`git log --name-only` checked in reviews 2–4) |
| SC-008: post-deploy check | Pass. The deploy job's smoke check against https://travel-check-api.onrender.com, awake: health and data version ok; the route list (24,297 routes) in 1,450 ms; LIT-LGA (36 itineraries) in 141 ms; ABE-ABQ (3 itineraries) in 107 ms, within the 1-second target (SC-004). The image package is private (anonymous pulls refused). The site, rebuilt with `API_BASE`, is allowed by CORS |

## Checks

- **CI on the branch:** `checks` (pipeline), `api-checks`, `web-checks`, `web-browser` and `web-lighthouse` pass. At the final commit: the pipeline suite has 602 tests, the API 109, the web unit and component suites 1,197, and the browser suites over 130, including 8 new reference screenshots of the route messages.
- **Image:** 463 MB with the fixture database. It answers health and a route in the CI job. Memory in a local container was 61 MB.

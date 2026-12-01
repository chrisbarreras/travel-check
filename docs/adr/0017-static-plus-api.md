# ADR-0017: Static files and an API together; every value precomputed; free hosting first

- **Status:** Accepted (2026-11-28, with the approved plan of feature 006, `risk-api`). Extends [ADR-0001](0001-static-first-delivery.md) and [ADR-0003](0003-duckdb-parquet-before-postgres.md). Settles the Phase 2 API host left open by [ADR-0002](0002-technology-stack.md) and [ADR-0015](0015-static-hosting-github-pages.md).
- **Date:** 2026-11-28

## Context

ADR-0001 planned for the Phase 2 API to replace the static files. Before Phase 2 the owner weighed static files only, an API only, or both. Measurements made while planning `risk-api` (specs/006 research R1):
- 146,444 built itineraries on 24,297 origin/destination pairs.
- About 311,000 paired bootstrap intervals for faster alternatives and connecting options. At 0.084 s each, that is about 7 CPU-hours in all.
- The free hosting tier the owner chose gives 0.1 CPU and 512 MB of memory, and sleeps after 15 minutes without requests.

The owner also decided that the full derived dataset should be served only through the API, not published as a download, while the repository stays public.

## Decision

- **Both.** The static showcase files remain the data format and the fallback. The explorer loads showcase routes from them at once, and every other route from the API.
- **Everything precomputed.** The pipeline's `serve` stage computes every value the explorer shows for every built itinerary, intervals included, on the owner's machine. It writes one read-only DuckDB file of complete route responses. The API looks routes up and computes only the rate at a requested transfer time, a count over stored daily data.
- **Hosting.** The API runs as a container on Render's free web service until the site goes public on the custom domain, then on a small paid always-on instance.
- **Private data.** The database is kept in a release of a private repository. CI downloads it with a read-only token, builds a private container image and triggers the deploy. The public repository records only the database's checksum, size and data version.
- **One version.** Each API response carries the data version: the code version, the commit the data was built from, and the configuration and notes checksums. The explorer uses API data only when that version equals the static files', so definitions never mix across builds.

## Consequences

- Each request is one lookup, which is fast even at 0.1 CPU. There is no cache to invalidate, and a restart loses nothing.
- Updating data means rerunning the pipeline (about an hour), uploading the database and publishing the static files from the same run.
- The free tier sleeps. The first request after a quiet spell waits up to about a minute. Showcase routes are unaffected, and other routes show a waking message.
- The API is a second deployable, with its own checks and an owner-run setup step (accounts and secrets) before the first deploy.
- Anyone with the public source data can rebuild the dataset with the public pipeline. "Served only through the API" limits casual bulk copying; it is not secrecy.

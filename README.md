# Travel Check

A map-first explorer that compares how reliable flight itineraries are, using real historical on-time data: not only how long a trip takes, but how often its connection would actually have worked.

**Live: https://chrisbarreras.github.io/travel-check/**

![Travel Check: the landing comparison, the map and itinerary list, a selected itinerary with the transfer-time slider, its insight panels, and the "How the numbers work" page](docs/media/travel-check.gif)

**Status: Phase 0, the data feasibility experiment, is complete; the decision is GO.** Before building any interface, the project checked whether public flight data shows meaningful differences in connection feasibility between itineraries a traveler would otherwise consider equivalent. It does: 81 showcase examples in 9 origin/destination pairs across 5 hubs, from July 2024 to June 2025 (decision in [ADR-0012](docs/adr/0012-phase0-go-no-go.md); full report in [reports/phase0/summary.md](reports/phase0/summary.md)). The Phase 0 results are frozen at the git tag `phase0-final`.

**Phase 1, the static showcase explorer, is complete** (live at the link above).
- **Showcase data pipeline (complete):** builds the curated, validated JSON the explorer loads ([spec](specs/002-showcase-data-pipeline/spec.md)). It has schedule-based itinerary identity, per-day data for a transfer-time slider, and traveler insights.
- **Web foundation (complete):** the React app, its automated tests and CI, and the deployment to GitHub Pages; the landing view shows one real comparison, with every rate's sample, period and definition ([spec](specs/003-web-foundation/spec.md)).
- **Explorer core (complete):** all 12 showcase routes in three linked views, a map of curved paths through each hub, an itinerary list and a timeline, with the selection in the address so any view can be linked ([spec](specs/004-explorer-core/spec.md)).
- **Explorer insights (complete):** a transfer-time slider that recomputes each rate in the browser from the published daily data, a reliability meter, failure bar and monthly view with disruption notes, traveler-insight panels (faster alternatives, better connecting flight, buffer), a "Find this itinerary" link, and a "How the numbers work" page ([spec](specs/005-explorer-insights/spec.md)).

**Phase 2, the API and search, is complete** except the custom domain and Google Play.
- **Risk API:** a read-only API over every built one-stop itinerary (195,364 on 28,404 origin/destination pairs, through 95 connecting airports), precomputed by the pipeline in the Phase 1 shape. The explorer opens any covered route by its address, `?route=ORIGIN-DEST`. The showcase routes stay instant from the static files while the free-tier API wakes ([spec](specs/006-risk-api/spec.md), [ADR-0017](docs/adr/0017-static-plus-api.md)).
- **Route search:** "Find a trip" above the explorer. Browse every covered itinerary between two airports, with filters for airline, hub, departure time, minimum feasibility and date, or paste flight numbers from a booking or confirmation email. A lookup has a shareable link, for example `/check?flights=DL988,DL1497&date=2026-03-18`. Numbers that are not in the data, flights that do not connect, and dates outside the data period are each named plainly, never guessed. Pasted text stays in the browser ([spec](specs/007-route-search/spec.md)).
- **Coverage fallbacks:** when two flights are not a covered itinerary, the page says why. It shows:
  - each flight's own on-time record;
  - how similar connections at that hub worked, labelled as not these flights;
  - covered alternatives between the same airports.

  Flights seen on too few days show their counts with a plain uncertainty range, never a rate ([spec](specs/008-coverage-fallbacks/spec.md)).
- **Installable app:** the site installs to a phone or computer from the browser's own menu, or from the footer's "Install the app" button.
  - The 12 example routes work without a connection.
  - On Android and desktop Chrome or Edge, the text of a booking can be shared straight to the app. It is read on the device; only the flight numbers and the date are looked up.
  - On an iPhone, use Share → Add to Home Screen. Sharing text to the app is not supported there.

  The custom domain and Google Play are prepared for the owner ([guide](docs/app-release.md), [spec](specs/009-installable-app/spec.md)).
- **Trips with two stops:** paste three flight numbers, or choose two airports, to see on what share of days the whole trip worked and which connection failed more often. It covers 7,729 sold trips on 2,004 pairs. The rate is counted day by day over all three flights, never by multiplying two rates ([spec](specs/010-multi-stop/spec.md)).
- **Newer data:** results cover the latest 12 months of flights, and connections at any airport where they are sold, not only at 7 large hubs. The ticket sample that decides which trips are sold is published later and keeps its own, stated period ([spec](specs/011-more-data/spec.md), [ADR-0020](docs/adr/0020-each-source-its-own-period.md)).
- **Next:** the custom domain and Google Play. See the [roadmap](docs/roadmap.md) and the [Phase 2 decision log](specs/phase2-decisions.md).

## How the numbers work

- **Data:** U.S. Bureau of Transportation Statistics on-time records for every scheduled flight, November 2025 to October 2026, and the DB1B ticket sample (July 2024 to June 2025, the latest published) for which routings are actually sold.
- **Itinerary:** an airline's one-stop routing identified by its schedule (route and departure-time window), so it survives flight renumbering.
- **"Worked":** on each day both flights were scheduled to connect, the actual time from the inbound flight's gate arrival to the outbound flight's gate departure was at least the transfer time (by default the published minimum connection time) plus a 15-minute boarding cutoff. A cancelled or diverted leg counts as not working.
- **Rate:** the share of those days that worked, always shown with its number of days and period. Fewer than 30 days shows "insufficient data", not a rate.
- **Comparisons** between itineraries carry a 95% bootstrap interval. The data has no passenger records, so this measures whether the connection was feasible, not what happened to travelers.

Full definitions: the site's "How the numbers work" page and [docs/methodology.md](docs/methodology.md).

## Run the Phase 0 pipeline

Requires [uv](https://docs.astral.sh/uv/) (it installs Python 3.13) and about 6 GB of disk space (each DB1B quarter is extracted to about 2 GB while it is processed, then deleted).

The Phase 0 code and results are frozen at the tag `phase0-final`; the current code no longer reads its configuration.

```bash
git checkout phase0-final                                # back to the current code: git checkout main
cd pipeline
uv sync
uv run pytest                                            # unit and end-to-end tests, no network
uv run flight-pipeline run --config ../config/phase0.toml   # download, analyze, report
uv run flight-pipeline verify --config ../config/phase0.toml  # rerun and compare with the committed results
```

Every input is pinned by checksum in [config/phase0.toml](config/phase0.toml), so `run` reproduces the committed numbers exactly. Details: [quickstart](specs/001-bts-connection-experiment/quickstart.md). The analysis notebook (`uv run marimo edit ../notebooks/phase0_connection_experiment.py`) only reads the pipeline's outputs.

## Build the Phase 1 showcase data

The same pipeline on newer data: on-time records from November 2025 to October 2026, the ticket sample from July 2024 to June 2025, and passenger counts from September 2025 to August 2026. All are pinned in [config/phase1.toml](config/phase1.toml) (the default). Generating the TypeScript types also needs Node.js 20 or later.

```bash
cd pipeline
uv run flight-pipeline run                # download, then every stage: curate, insights, publish, serve (about 1 hour, then 6 hours for serve)
uv run flight-pipeline schemas            # JSON Schema and TypeScript types into shared/
uv run flight-pipeline verify             # rerun and compare every output byte for byte
uv run flight-pipeline schemas --check    # what CI runs: fails when shared/ is stale
```

When the raw files are already in place, `run --no-acquire` skips the download.

The explorer reads `site-data/showcase/`; the data contract is [contracts/outputs.md](specs/002-showcase-data-pipeline/contracts/outputs.md), and every published definition links to [docs/methodology.md](docs/methodology.md#phase-1-showcase-data-feature-002-showcase-data-pipeline). Details: [quickstart](specs/002-showcase-data-pipeline/quickstart.md).

## Run the API

The API serves the database the pipeline's `serve` stage writes (every built itinerary; about 6 hours on 16 cores). `run`, above, ends with that stage; `serve` alone needs its earlier stages' outputs. Its tests use a small database built from fixed example files in this repository, so they need neither the raw data nor the private dataset.

```bash
cd pipeline && uv run flight-pipeline serve      # writes data/derived/phase1/api/travelcheck.duckdb
cd ../api
uv sync
uv run pytest                                    # fixture database, no network
TRAVELCHECK_DB=../data/derived/phase1/api/travelcheck.duckdb uv run uvicorn --factory travelcheck_api.app:create_app
```

Contract: [contracts/api.md](specs/006-risk-api/contracts/api.md). Deployment and the one-time setup: [quickstart](specs/006-risk-api/quickstart.md).

## Run the web app

Requires Node.js 24 (see [web/.nvmrc](web/.nvmrc)). The browser tests also need Docker, because screenshots are compared only inside the pinned Playwright image.

```bash
cd web
npm ci
npm run dev                  # local development server
npm run lint && npm run typecheck && npm test   # static checks, unit and component tests
npm run build && npm run size                   # build (data copied unchanged) and budgets
npm run test:browser:docker  # end-to-end, visual, accessibility and keyboard tests in Docker
npm run lighthouse           # performance and accessibility budgets (needs Chrome)
npm run test:visual:update   # rewrite the visual references, then review the image diffs
```

Every command and CI job is listed in [contracts/checks.md](specs/003-web-foundation/contracts/checks.md). The page loads data only through `web/src/data/`, which validates each file against the generated schema ([docs/architecture.md](docs/architecture.md)).

## Repository map

| Path | Contents |
|---|---|
| [docs/roadmap.md](docs/roadmap.md) | Phases 0–5 and their features |
| [docs/methodology.md](docs/methodology.md) | How every number is defined and computed |
| [docs/design.md](docs/design.md) | Visual and interaction direction for the explorer |
| [docs/adr/](docs/adr/README.md) | Architecture decision records |
| [specs/](specs/) | Spec Kit feature specifications, plans, tasks and reviews |
| [pipeline/](pipeline/) | Python data pipeline (`flight_pipeline`) and its tests |
| [web/](web/) | The Travel Check web app (React, TypeScript, Vite) and its tests |
| [api/](api/) | The read-only Travel Check API (FastAPI) and its tests |
| [docs/architecture.md](docs/architecture.md) | System overview and data flow |
| [reports/phase0/](reports/phase0/) | Committed Phase 0 results, data-quality counts and run manifest |
| [reports/phase1/](reports/phase1/) | The Phase 1 rerun's results with schedule-slot itineraries |
| [site-data/showcase/](site-data/showcase/) | Published showcase JSON for the explorer, with its manifest |
| [shared/](shared/) | The data contract shared by the pipeline and the explorer: JSON Schema, generated TypeScript types, shared test cases |
| [notebooks/](notebooks/) | marimo analysis notebook |

The project follows spec-driven development with [GitHub Spec Kit](https://github.com/github/spec-kit) under the rules in [.specify/memory/constitution.md](.specify/memory/constitution.md).

## Data and attribution

- Flight data: U.S. Department of Transportation, Bureau of Transportation Statistics (TranStats): Marketing Carrier On-Time Performance, T-100 Domestic Segment (U.S. Carriers) and the Airline Origin and Destination Survey (DB1B Market).
- Airport time zones: [airportsdata](https://github.com/mborsetti/airportsdata), MIT License, Copyright (c) 2020- Mike Borsetti (includes data Copyright (c) 2014 mwgg).
- Time-zone rules: tzdata, Apache License 2.0.

Results describe **connection feasibility** from historical schedules and actual gate times. They are not predictions, and they do not describe what happened to any traveler.

## Licence

Copyright (c) 2026 Christopher T. Barreras Consulting. All rights reserved. The code and documentation are published for viewing only; see [LICENSE](LICENSE). Third-party data and software keep the licences listed above.

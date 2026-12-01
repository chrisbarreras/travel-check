# Feature Specification: Risk API

**Feature Branch**: `006-risk-api`

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Phase 2 feature risk-api from docs/roadmap.md: a read-only backend that serves connection-feasibility results for every built one-stop itinerary, not only the 12 showcase routes, in the same response shape as the Phase 1 showcase data, with the explorer reading from it and keeping the static showcase files as the fallback." The owner approved the Phase 2 decisions on 2026-11-28 (static files and an API, both; Render's free tier first; the full derived dataset served only through the API) and asked for recommended decisions to be adopted directly.

## Context

Phase 1 published 12 curated routes as static files. The pipeline already builds far more:
- 146,444 recurring one-stop itineraries;
- 24,297 origin/destination pairs;
- 252 origin airports;
- 7 hubs;
- July 2024 to June 2025.

So far it has computed day-by-day outcomes only for the 593 itineraries in its selected pairs. This feature does three things:
- computes results for every built itinerary;
- serves them from a read-only API in the same shape the explorer already reads;
- points the explorer at the API, so any covered route can be opened by its address.

The showcase files stay as the fallback, so the 12 showcase routes still open instantly while the free-tier API wakes up.

An estimate made while planning Phase 2 puts the daily data for all itineraries at about 400 MB uncompressed. That is about 9 bytes per connecting day, over about 44 million connecting days. This feature measures the real figure and records it.

Search across routes, the paste box and flight-number links come in `route-search`. This feature makes every route reachable by address and through the API; it adds no search interface.

## Clarifications

### Session 2026-11-28

The owner asked for recommended decisions to be adopted directly. Each answer below is the recommended option.

- Q: Which itineraries does the API cover? → A: Every itinerary the pipeline builds under the Phase 1 rules (sold routing, recurring connection, layover limits), on every origin/destination pair. The 30-paired-day minimum is applied to each rate, not used to drop itineraries, so a thin itinerary appears with "insufficient data" and its counts.
- Q: Does a route from the API carry the same insights as a showcase route? → A: Yes. The response shape is the same as the Phase 1 route file, and every field means the same thing. That covers failure types, the monthly view, the buffer, connecting options, faster alternatives, schedule warnings and the "Find this itinerary" link. Nothing is dropped silently. A route whose comparisons are still being computed says so (see FR-008).
- Q: Which numbers are precomputed and which are computed on request? → A: All of them are precomputed by the pipeline, including the comparisons that need paired bootstrap intervals (faster alternatives and connecting options). Only the rate for a requested transfer time is computed on request, because it is a cheap count over the stored daily data. *Revised during planning (research R1):* the feature description proposed computing intervals on first request and caching them. The measurement showed about 311,000 intervals across all routes, at about 0.084 s each, so about 7 CPU-hours in all. Computed offline on the owner's 16-core machine, that is about 30 minutes. On the free tier's fraction of a CPU, the largest route alone would take minutes on first request. Precomputing also removes the cache and its invalidation.
- Q: How is "the full derived dataset is served only through the API" honored in a public repository? → A: The derived data is not committed and not published as a download. The deployment gets it from private storage; the public repository records its checksum, size and how to rebuild it. The API has no bulk-export operation, and it limits how fast one client can read. The pipeline code stays public, so anyone with the public source data can rebuild the dataset.
- Q: What does the explorer do while the API is asleep or unreachable? → A: Showcase routes load from the static files at once, then switch to API data silently if it arrives. Any other route shows a plain message: "Waking the data service, this can take up to a minute". It retries automatically, and after the time limit it says the route is unavailable right now, with a link back to the showcase. It never shows a stale or guessed number.
- Q: How does a visitor reach a non-showcase route in this feature? → A: By address, with the same `?route=ORIGIN-DEST` selection that already exists (ADR-0010). The route picker keeps listing the 12 showcase routes; search comes in `route-search`.
- Q: What response time is required? → A: Once the service is awake, a complete route response within 1 second for 95% of requests, the largest route included. Waking from sleep is excluded: it is a property of the free hosting tier, handled by the fallback above.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Open any covered route by its address (Priority: P1)

A traveler or reviewer opens the explorer with the address of any covered origin/destination pair, for example a route not among the 12 showcase routes. The explorer shows that route's one-stop itineraries in its list, timeline and map views. Each itinerary has its connection-feasibility rate, sample, period and definitions, the transfer-time slider and the insight panels, exactly as on a showcase route.

**Why this priority**: This is the reason for the feature. It turns a 12-route demo into coverage of every built route, and it is visible without any new interface.

**Independent Test**: Open the explorer at the address of a non-showcase covered route against a running service, and check every number on screen against the service's data. It can be tested without search, the fallback or deployment.

**Acceptance Scenarios**:

1. **Given** a covered route that is not a showcase route, **When** a visitor opens its address, **Then** the explorer shows all of the route's itineraries with the same views, definitions, slider and panels as a showcase route.
2. **Given** an itinerary on that route with fewer than 30 paired days, **When** it is shown, **Then** it shows "insufficient data" with its counts, and no rate, rank or comparison.
3. **Given** an address naming a pair the data does not cover, or a malformed pair, **When** it is opened, **Then** the explorer says plainly that this route is not covered in the data period, and links back to the showcase. It never shows an empty or guessed result.
4. **Given** any showcase route, **When** it is read from the service instead of the static files, **Then** every itinerary, comparison and disruption note in the published showcase file is identical in the service's document. The document may list more itineraries, because a showcase file shows at most 12 of a route's itineraries (revised in review round 1).
5. **Given** a showcase route opened by its address, **When** the service answers, **Then** the explorer adds the itineraries the file leaves out, so every built itinerary on that route can be opened too.

---

### User Story 2 - Results for every built itinerary, measured and reproducible (Priority: P1)

The project owner runs the pipeline and gets results for every built itinerary, not only the selected pairs. The run records the dataset's total size, its largest route, and the time it took. Rerunning it reproduces the same results byte for byte.

**Why this priority**: The API has nothing to serve without it. The measurement also settles how large the static fallback could be.

**Independent Test**: Run the pipeline on a small fixture dataset and on the full data. Check that every built itinerary has a result, that the recorded measurements are present, and that the verification rerun matches.

**Acceptance Scenarios**:

1. **Given** the built itineraries, **When** the pipeline runs, **Then** every itinerary has daily outcomes, a result at the published minimum connection time, and the precomputed insight values.
2. **Given** a completed run, **When** its manifest is read, **Then** it states the itinerary and route counts, the total size, the largest route and its size, and the input checksums.
3. **Given** the same pinned inputs, **When** the verification rerun runs, **Then** it reproduces the derived data exactly. The 12 showcase routes' values match the committed showcase files.

---

### User Story 3 - The explorer keeps working while the service sleeps or fails (Priority: P2)

A reviewer opens the live site after it has been idle. The free-tier service is asleep. The showcase example appears immediately from the static files. If the reviewer opens a non-showcase route, the page says the data service is waking up, retries, and shows the route when it answers. If the service is down, the page says so plainly.

**Why this priority**: The free tier sleeps after 15 minutes idle, and the first impression of a portfolio link must not be a broken page.

**Independent Test**: In the browser tests, run the explorer with the service unreachable, slow, and returning errors. Check what each showcase and non-showcase route shows.

**Acceptance Scenarios**:

1. **Given** the service is unreachable, **When** a visitor opens a showcase route, **Then** it shows from the static files with no error and no delay caused by the service.
2. **Given** the service is waking, **When** a visitor opens a non-showcase route, **Then** a waking message is shown and announced to screen readers. The route appears without a reload once the service answers.
3. **Given** the service has not answered within the time limit, or answers with an error, **When** the visitor waits, **Then** the page says the route is unavailable right now and offers a retry and the showcase. No partial or stale number is shown.
4. **Given** a showcase route already on screen from the static files, **When** the service's data for it arrives, **Then** no value on screen changes; the list may only gain the itineraries the file left out (User Story 1, scenarios 4 and 5). If the service fails, or its document disagrees with any shown value, the file's list stays.

---

### User Story 4 - Recompute a rate for any transfer time on any route (Priority: P2)

A traveler moves the transfer-time slider on a non-showcase itinerary. The rate updates for that transfer time, with its sample and period. It is computed by the same rule and the same shared test cases as the browser version, so the browser and the service always agree.

**Why this priority**: The slider is the explorer's most distinctive interaction. Phase 2 moves the calculation into the service, which must never disagree with the browser.

**Independent Test**: Run the shared slack-feasibility test cases against the service's calculation, and compare the service's answer with the browser's for every itinerary on a sample of routes at several transfer times.

**Acceptance Scenarios**:

1. **Given** any itinerary and any transfer time within the slider's range, **When** the service computes the rate, **Then** it equals the browser's calculation from the same daily data.
2. **Given** a transfer time outside the allowed range or not a whole number of minutes, **When** it is requested, **Then** the service rejects it with a clear message and computes nothing.
3. **Given** the shared test cases, **When** the service's test suite runs, **Then** every case passes, and the same file is used by the browser's tests.

---

### User Story 5 - Deployed, checked and typed end to end (Priority: P3)

The service is deployed automatically from `main` and checked after each deploy. Every change runs its tests, type checks and build. The explorer's types for the service's responses are generated from the service's own description of its data, so the two cannot drift apart.

**Why this priority**: This gives the full-stack evidence the portfolio needs, and it keeps the free-tier deployment reliable without manual steps.

**Independent Test**: Open a pull request that changes a response field without regenerating the types, and check that the checks fail. On a merge, check that the deployment and its post-deploy check run.

**Acceptance Scenarios**:

1. **Given** a pull request, **When** checks run, **Then** the service's tests, type checks, build and the generated-types check all run and block the merge on failure.
2. **Given** a merge to `main`, **When** the deployment finishes, **Then** an automated check confirms the deployed service answers for a showcase route and a non-showcase route with the expected data version.
3. **Given** a response field changed in the data models, **When** the generated types are stale, **Then** CI fails.

### Edge Cases

- **Route with one itinerary, or with a hundred.** Both are served. The largest route's comparisons still meet the first-request target (SC-004).
- **Reverse direction.** `A-B` and `B-A` are separate routes. A request for a pair covered only in the other direction says so and links to it.
- **Restart.** The free tier may restart at any time. Nothing is lost, because every response is read from the precomputed data built into the deployment.
- **Data version change.** After a redeploy with new data, the explorer compares the service's data version with its static files and treats a mismatch as "unavailable" until both are updated together. Every response states its data version and period.
- **Too many requests from one client.** The client is slowed down with a clear "too many requests" response and a retry time. Normal explorer use never reaches the limit.
- **Itinerary not in the route, or unknown itinerary.** A clear "not found" response, never another itinerary's data.
- **Codeshare and partner connections.** Shown exactly as the pipeline labels them in Phase 1. Nothing new is inferred.
- **Browser and service disagree.** Not possible by design (FR-006); the shared test cases and a cross-check test (SC-003) guard it.

## Requirements *(mandatory)*

### Functional Requirements

**Data coverage**

- **FR-001**: The pipeline MUST compute daily outcomes and results for every itinerary it builds, on every origin/destination pair, using the Phase 1 method unchanged (connection feasibility, layover limits, boarding cutoff, minimum connection time, quality exclusions).
- **FR-002**: The pipeline MUST precompute, for every itinerary:
  - its daily slack and outcome;
  - its rate at the published minimum connection time;
  - its failure counts and its monthly values;
  - its buffer and its schedule warnings.

  Each value MUST have the same definition as in Phase 1.
- **FR-003**: Each run MUST record in its manifest:
  - the itinerary and route counts;
  - the total derived-data size and the largest route with its size;
  - the run duration;
  - the input checksums and the data version.

  The verification rerun MUST reproduce the derived data byte for byte.
- **FR-004**: For the 12 showcase routes, every itinerary, comparison and disruption note in a committed showcase file MUST be identical in the service's document, which lists every built itinerary of the route (a showcase file shows at most 12). The pipeline MUST fail when they differ (revised in review round 1).

**Service behavior**

- **FR-005**: The service MUST provide, read-only:
  - the list of covered routes, with their itinerary counts and data period;
  - each route in the same shape as the Phase 1 route file;
  - each itinerary on its own;
  - a rate for an itinerary at a requested transfer time.
- **FR-006**: The transfer-time rate MUST use the same rule as the browser, defined by the shared slack-feasibility test cases, and both MUST run those same cases.
- **FR-007**: Every rate and comparison the service returns MUST carry its definition key, sample size and data period. With fewer than 30 paired days, it MUST return "insufficient data" with counts and no rate, rank or comparison (constitution, Principle I).
- **FR-008**: Comparisons that need paired intervals MUST be precomputed by the pipeline for every itinerary, so every route response is complete. A response MUST NOT omit them or mark them pending (see the revised clarification and research R1).
- **FR-009**: Computation MUST be deterministic: the same inputs give the same derived data, including bootstrap intervals, and the same data version and request give the same response.
- **FR-010**: Invalid requests MUST get a clear error and no data:
  - an unknown or malformed route;
  - an unknown itinerary;
  - a transfer time out of range.

  A route covered only in the reverse direction MUST be reported as such.
- **FR-011**: The service MUST offer no bulk export of the dataset. It MUST limit the request rate per client, with a clear "too many requests" response that says when to retry, and the limit MUST stay above normal explorer use.
- **FR-012**: Every response MUST state its data version (code version, the commit the data was built from, and the configuration and notes checksums) and period. The explorer MUST accept service data only when its data version equals the version of the static files it already loaded, so definitions and assumptions never mix across builds.
- **FR-013**: The service MUST accept browser requests only from the explorer's own addresses.
- **FR-014**: The service MUST expose a health check that reports readiness and the data version, for the deployment check and for the explorer's waking logic.

**Explorer**

- **FR-015**: The explorer MUST read routes through its existing data-access module, from the service, for any covered route named in the address. Every view, definition, slider and panel MUST work the same as on a showcase route.
- **FR-016**: For the 12 showcase routes, the explorer MUST show the static files at once, without waiting for the service. When the service answers with the same data version, the explorer MUST add the itineraries the file leaves out, without changing any value already shown.
- **FR-017**: For any other route while the service is asleep or slow, the explorer MUST:
  - show a waking message announced to screen readers after one second without an answer (SC-005), and retry automatically;
  - after a time limit of about 90 seconds, or on an error, say the route is unavailable right now, with a retry and a link back to the showcase.

  It MUST never show a partial, stale or guessed number.
- **FR-018**: An address naming a route outside the data MUST produce a plain "not covered in the data period" message with a link back to the showcase.
- **FR-019**: The explorer's types for service responses MUST be generated from the same Pydantic models that define the service's interface, through the generated JSON Schema, and the published OpenAPI description MUST be generated from them too. CI MUST fail when either is stale (constitution, Principle IV; revised with research R5 and in review round 7).

**Privacy of the derived data, delivery and checks**

- **FR-020**: The derived dataset MUST NOT be committed to the public repository or published as a download. The deployment MUST obtain it from private storage, and the public repository MUST record its checksum, size, and how to rebuild it.
- **FR-021**: The service MUST deploy automatically from `main` to the chosen free-tier host. After each deploy, an automated check MUST confirm that the service answers for one showcase route and one non-showcase route with the expected data version.
- **FR-022**: CI MUST run the service's tests, type checks and build on every pull request and block merges on failure (the `api-checks` job is a required check in the `main` ruleset). Service tests MUST use a small fixture dataset and no network (constitution, Principle II).
- **FR-023**: Accessibility, keyboard behavior and phone layouts for API-served routes MUST meet the same checks as showcase routes. The explorer's existing performance budgets MUST still hold.
- **FR-024**: The methodology, architecture and README docs MUST describe the service, its data coverage, and the fallback. A new decision record MUST extend ADR-0001 and ADR-0003 with the static-plus-API decision and the hosting choice.

### Key Entities

- **Covered route**: an origin/destination pair with at least one built itinerary. It has the pair, its itinerary count and the data period.
- **Route result**: everything the explorer shows for a route, in the Phase 1 route-file shape. It has the itineraries with their results and insights, the route's definitions, the airports it names, and the data version and period.
- **Itinerary result**: one itinerary's identity (airline, hub, schedule slots), its daily slack and outcomes, its rate with sample and period, and its insights.
- **Transfer-time rate**: an itinerary's rate at one transfer time, with its counts, sample, period and definition.
- **Data version**: identifies one build of the derived data. It has the version, its period, its input checksums, its size measurements, and the time it was built.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of built itineraries on 100% of covered routes can be opened in the explorer by address, and each shows a rate or "insufficient data", never an empty or guessed value.
- **SC-002**: For the 12 showcase routes, 100% of the itineraries, comparisons and disruption notes in the committed showcase files are served with identical values.
- **SC-003**: Over a test sample of at least 20 routes, every itinerary at 5 or more transfer times gives the same rate from the service and from the browser, and 100% of the shared test cases pass in both.
- **SC-004**: Once the service is awake, 95% of route requests return complete, comparisons included, within 1 second, the largest route included.
- **SC-005**: With the service unreachable, showcase routes appear as fast as in Phase 1, within the existing performance budgets. Other routes show the waking message within 1 second and never show a number.
- **SC-006**: The verification rerun reproduces the derived data byte for byte, and the manifest records the total size and the largest route.
- **SC-007**: No part of the derived dataset is present in the public repository's files or history. Reading the whole dataset through the service is slowed by the request limit to at least 24 hours for one client.
- **SC-008**: Every deploy from `main` is followed by a passing automated check against the live service, with no manual step.

## Out of Scope

- Search across routes, the paste box, flight-number links and the `/check` link format (`route-search`).
- Coverage fallbacks: per-flight history, hub-level statistics, small-sample counts below the floor (later Phase 2).
- Itineraries with two or more stops.
- More hubs, a longer data period, or new data sources.
- The custom domain `travelcheck.barreras.codes`, the installable web app and the Google Play package (`installable-app`).
- A paid always-on instance. The free tier is used until the site goes public on the custom domain.
- Accounts, saved trips, alerts or any user data. The service stores nothing about visitors beyond what rate limiting needs in memory.
- Changing any Phase 1 definition or method.

## Assumptions

- **Scope of itineraries:** the itineraries are the ones the pipeline already builds under the Phase 1 rules: 146,444 itineraries on 24,297 pairs, from 252 origins through 7 hubs.
- **Cost estimate:** the daily matching costs about 3 ms per itinerary, and each paired interval about 0.084 s (measured 2026-11-28). A full run is therefore expected to take well under two hours on the owner's 16-core machine.
- **Free tier:** Render's free web service sleeps after 15 minutes without requests, takes up to about a minute to wake, and provides 750 instance hours a month. It may restart at any time, and it keeps no files between restarts. The derived data is therefore built into the deployment, not written at run time. Hosting terms are rechecked when the deployment is set up (ADR-0002).
- **Private storage:** for the derived dataset, a private storage location the deployment can read, such as a private repository's release or a private bucket. It is chosen in the plan, with no paid service needed.
- **Fixture data:** the service's tests run on a small, committed fixture made from synthetic or showcase data, never on the private dataset.
- **Transfer-time range:** the slider's range from Phase 1 applies to the service.
- **Request limit:** the per-client limit is set in the plan from measured explorer use. Its purpose is to make bulk reading impractical, not to protect against determined attackers.
- **Bootstrap cost:** paired bootstrap intervals follow the Phase 1 settings (10,000 resamples, fixed seed) and are computed in parallel by the pipeline. The plan may reduce their cost, but not change their results.
- **Dependencies:**
  - the Phase 1 pipeline, data contract and shared test cases (features 002 and 005);
  - the explorer's data-access module (feature 003);
  - the address-based selection (ADR-0010).

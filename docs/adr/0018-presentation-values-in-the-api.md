# ADR-0018: The API may derive presentation values from stored counts

- **Status:** Accepted (2026-12-16, with feature 008, `coverage-fallbacks`). Amends the "Everything precomputed" clause of [ADR-0017](0017-static-plus-api.md).
- **Date:** 2026-12-16

## Context

ADR-0017 says the API "computes only the rate at a requested transfer time". Feature 008 adds values that are simple functions of counts the pipeline stores:
- a flight record's on-time share;
- a hub pool's share;
- the small-sample range: the Wilson interval in whole tenths;
- the reason two flights form no covered itinerary, chosen among the legs of two flight numbers.

Precomputing every one would mean:
- a rate column on 222,038 flight records and 103 hub pools, which is easy;
- the Wilson tenths for every itinerary and record below the minimum, which is easy;
- a reason for every pair of flight numbers in the data, which is not possible: 34,430² pairs.

Review round 2 of feature 008 found that the code already worked this way, but no document said so.

## Decision

The API may compute presentation values from stored counts, under four conditions:
- every function used is the pipeline's own (`flight_pipeline.fallbacks`), so the pipeline, the API and the tests share one implementation;
- shared test cases cover them where a definition is involved (`shared/test-cases/small-sample.json`);
- each takes constant time per record, or at most one comparison per pair of the two numbers' stored legs;
- none needs the daily data or any resampling.

Statistics that need the daily data or resampling stay precomputed by the pipeline. These include paired days, feasibility counts, intervals, pooled counts and monthly results.

## Consequences

- The reason for any pair of flight numbers is available without a table of every pair.
- The validator checks the stored counts. The derived values are checked by the shared functions' tests and the API tests on the fixture.
- The response-time target still holds: the fallback lookups' local 95th percentile is under 100 ms (specs/008 validation.md).

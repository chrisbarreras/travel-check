# Quickstart: Coverage Fallbacks

The automated checks are as in [feature 007's quickstart](../007-route-search/quickstart.md) section 1. Python commands use `uv run`.

## Full data

1. `cd pipeline && uv run flight-pipeline serve-search && uv run flight-pipeline serve-search --validate`

   Expected:
   - `flight_records` has 222,038 rows;
   - `hub_pools` has at most 7 × 5 × 3 = 105 rows;
   - no problems;
   - the data version is unchanged.
2. `cd api && uv run python scripts/benchmark.py <db> --search`

   Expected: a 95th percentile of at most 100 ms for every lookup type, including the fallback paths.
3. `cd api && uv run python scripts/fallback_check.py <db>` (SC-001)

   Expected: 1,000 random pairs of numbers that are both in the data but form no covered itinerary. Every one gets a reason and both records, with no error.
4. Publish with `publish_data.py`, then commit `api/data.lock.json`.

## By hand (optional; automated in the tests)

| Paste | Expected |
|---|---|
| Two numbers that meet at a non-hub airport | "Connections at <airport> are not analyzed", each flight's record |
| Two numbers through ATL that are not a covered itinerary | the reason, the hub figure labelled "not specific to these flights", alternatives |
| One number | its record per leg |
| A thin itinerary's numbers | counts with "roughly between a and b in 10 days", no percentage |

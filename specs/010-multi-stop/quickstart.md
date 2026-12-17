# Quickstart: Trips with Two Stops

Needs the derived data and the raw ticket files (`data/raw/db1b/`). Run from the named folder.

## 1. Tests

```bash
cd pipeline && uv run pytest tests/unit/test_two_stop.py   # the hand-checked days
cd api && uv run pytest tests/test_two_stop.py
cd web && npm test && npm run build && npm run test:browser
```

## 2. Build and check the full data (about 12 minutes)

```bash
cd pipeline
uv run flight-pipeline serve-search
uv run flight-pipeline serve-search --validate
```

Expected: `two_stop_trips` is the count in `measurements` of `api/data.lock.json`, and "API database valid". The check reads every trip through its model (SC-002) and recounts at least 200 trips from the flight data with separate code (SC-001).

## 3. Speed (SC-003)

```bash
cd api && uv run python scripts/benchmark.py ../data/derived/phase1/api/travelcheck.duckdb --search
```

Expected: each "two stops" group has a 95th percentile under 100 ms, and every lookup finds its trip.

## 4. By hand

1. `/check/?flights=` with the three numbers of any trip: the card, its details, the records.
2. The same flights in another order, with a date inside the period, and with a future date.
3. Three flights of three different trips: no rate, and both connections as buttons.
4. By airports: a pair with both lists, and one that only two-stop trips serve.

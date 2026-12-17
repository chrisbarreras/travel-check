"""Response times over every route of a database (specs/006 SC-004, research R11).

    uv run python scripts/benchmark.py <database> [--sample N] [--search]

Runs the app in-process (its DuckDB connection uses one thread) and requests each route
document once (or a sample of N routes, always including the largest), the way a browser
that accepts gzip does.
Prints the median, 95th percentile and maximum, and the slowest routes. The free tier's 0.1
CPU is expected to be about ten times slower than one local core, so the local 95th
percentile must be at most 100 ms for the 1-second target.

With ``--search`` (specs/007-route-search SC-004, research R9) it times the search endpoints
instead: the airport list, 200 two-number lookups of random itineraries' most common numbers,
200 one-number lookups and 50 lookups of numbers that are not in the data; and for two-stop
trips (specs/010 SC-003) their airports, 200 random pairs and the largest one, 200 lookups of a
trip's usual numbers, which must find it, and 100 of three flights that form no trip.
"""

from __future__ import annotations

import datetime as dt
import json
import random
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

import duckdb
from fastapi.testclient import TestClient
from flight_pipeline.serve import read_meta

from travelcheck_api.app import create_app
from travelcheck_api.settings import Limits, Settings

LOCAL_P95_MAX_MS = 100.0


def report(name: str, timings: list[tuple[float, str]]) -> bool:
    ms = sorted(t for t, _ in timings)
    p95 = ms[max(0, round(0.95 * len(ms)) - 1)]
    print(f"{name}: {len(ms)} requests")
    print(f"  median: {statistics.median(ms):.1f} ms")
    print(f"  95th percentile: {p95:.1f} ms (local limit {LOCAL_P95_MAX_MS:.0f} ms)")
    print(f"  maximum: {ms[-1]:.1f} ms")
    for t, what in sorted(timings, reverse=True)[:3]:
        print(f"    slowest: {what} {t:.1f} ms")
    return p95 <= LOCAL_P95_MAX_MS


def search(db: Path, app_settings: Settings) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.fallback_check import candidate_pairs
    from scripts.lookup_coverage import most_common

    rng = random.Random(0)
    cases = rng.sample(most_common(db), 200)
    pairs = [f"{a[0]}{a[1]},{b[0]}{b[1]}" for _, a, b in cases]
    singles = [p.split(",")[rng.randrange(2)] for p in pairs]
    missing = [f"ZZ{n}" for n in rng.sample(range(1, 10000), 50)]
    period = read_meta(db).period
    n_days = (period.end - period.start).days + 1
    # Dated lookups (a day in the period), and pairs that form no covered itinerary: the
    # latter run both one-number searches for the "using either flight" list (review round 1).
    dated = [
        f"{p}&date={period.start + dt.timedelta(days=rng.randrange(n_days))}" for p in pairs[:100]
    ]
    unmatched = [f"{pairs[k].split(',')[0]},{pairs[k + 1].split(',')[1]}" for k in range(0, 100, 2)]
    # specs/008: pairs that are not covered, built to meet at an airport (records, reason,
    # hub pool, alternatives).
    fallback = [f"{a}{n},{b}{m}" for (a, n), (b, m) in candidate_pairs(db, 200, seed=1)[100:]]
    groups = {
        "two numbers": pairs,
        "not covered (fallbacks)": fallback,
        "one number": singles,
        "dated": dated,
        "no covered connection": unmatched,
        "not in the data": missing,
    }
    ok = True
    with TestClient(create_app(app_settings)) as client:
        client.get("/v1/health")
        timings: list[tuple[float, str]] = []
        for _ in range(5):
            started = time.perf_counter()
            r = client.get("/v1/airports", headers={"Accept-Encoding": "gzip"})
            timings.append(((time.perf_counter() - started) * 1000, "airports"))
            if r.status_code != 200:
                return 1
        ok &= report("airports", timings)
        for name, queries in groups.items():
            timings = []
            for q in queries:
                started = time.perf_counter()
                r = client.get(f"/v1/lookup?flights={q}", headers={"Accept-Encoding": "gzip"})
                timings.append(((time.perf_counter() - started) * 1000, q))
                if r.status_code != 200:
                    print(f"{q}: HTTP {r.status_code}", file=sys.stderr)
                    return 1
            ok &= report(f"lookup, {name}", timings)
        ok &= two_stop(client, db, rng)
    return 0 if ok else 1


def two_stop(client: TestClient, db: Path, rng: random.Random) -> bool:
    con = duckdb.connect(str(db), read_only=True, config={"threads": 1, "memory_limit": "256MB"})
    rows = con.execute(
        "SELECT route_id, itinerary_id, document FROM two_stop_trips ORDER BY itinerary_id"
    ).fetchall()
    con.close()
    trips = {
        str(i): ",".join(leg["flight_number"] for leg in json.loads(d)["legs"]) for _, i, d in rows
    }
    sizes = Counter(str(r) for r, _, _ in rows)
    pairs = rng.sample(sorted(sizes), min(200, len(sizes)))
    sample = rng.sample(sorted(trips), min(200, len(trips)))
    mixed = [
        ",".join([*trips[a].split(",")[:2], trips[b].split(",")[2]])
        for a, b in zip(sample[:100], sample[100:], strict=False)
    ]
    groups: dict[str, list[tuple[str, str | None]]] = {
        "airports": [("/v1/two-stop/airports", None)] * 5,
        "pairs": [(f"/v1/two-stop/routes/{r}", None) for r in [*pairs, sizes.most_common(1)[0][0]]],
        "three numbers": [(f"/v1/two-stop/lookup?flights={trips[i]}", i) for i in sample],
        "three numbers, no trip": [(f"/v1/two-stop/lookup?flights={q}", None) for q in mixed],
    }
    ok = True
    for name, requests in groups.items():
        timings: list[tuple[float, str]] = []
        for path, wanted in requests:
            started = time.perf_counter()
            r = client.get(path, headers={"Accept-Encoding": "gzip"})
            timings.append(((time.perf_counter() - started) * 1000, path))
            if r.status_code != 200:
                print(f"{path}: HTTP {r.status_code}", file=sys.stderr)
                return False
            if wanted is not None and wanted not in {
                m["trip"]["itinerary_id"] for m in r.json()["matches"]
            }:
                print(f"{path}: did not find {wanted}", file=sys.stderr)
                ok = False
        ok &= report(f"two stops, {name}", timings)
    return ok


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: benchmark.py <database> [--sample N]", file=sys.stderr)
        return 2
    db = Path(argv[0])
    unlimited = Limits(
        route_per_minute=10**9,
        route_per_hour=10**9,
        other_per_minute=10**9,
        other_per_hour=10**9,
    )
    if "--search" in argv:
        return search(db, Settings(database=db, limits=unlimited))
    app = create_app(Settings(database=db, limits=unlimited))
    with TestClient(app) as client:
        listed = client.get("/v1/routes").json()["routes"]
        ids = [r["route_id"] for r in listed]
        client.get("/v1/health")  # warm up
        if "--sample" in argv:
            n = int(argv[argv.index("--sample") + 1])
            biggest = max(listed, key=lambda r: r["itinerary_count"])["route_id"]
            ids = sorted({biggest, *random.Random(0).sample(ids, min(n, len(ids)))})
        timings: list[tuple[float, str]] = []
        for route_id in ids:
            started = time.perf_counter()
            r = client.get(f"/v1/routes/{route_id}", headers={"Accept-Encoding": "gzip"})
            elapsed = (time.perf_counter() - started) * 1000
            if r.status_code != 200:
                print(f"{route_id}: HTTP {r.status_code}", file=sys.stderr)
                return 1
            timings.append((elapsed, route_id))
    ms = sorted(t for t, _ in timings)
    p95 = ms[max(0, round(0.95 * len(ms)) - 1)]
    print(f"routes: {len(ms)}")
    print(f"median: {statistics.median(ms):.1f} ms")
    print(f"95th percentile: {p95:.1f} ms (local limit {LOCAL_P95_MAX_MS:.0f} ms)")
    print(f"maximum: {ms[-1]:.1f} ms")
    for t, route_id in sorted(timings, reverse=True)[:5]:
        print(f"  slowest: {route_id} {t:.1f} ms")
    return 0 if p95 <= LOCAL_P95_MAX_MS else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

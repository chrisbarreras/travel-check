"""Response times over every route of a database (specs/006 SC-004, research R11).

    FLIGHT_PIPELINE_THREADS=1 uv run python scripts/benchmark.py <database> [--sample N]

Runs the app in-process with one DuckDB thread and requests each route document once (or a
sample of N routes, always including the largest), the way a browser that accepts gzip does.
Prints the median, 95th percentile and maximum, and the slowest routes. The free tier's 0.1
CPU is expected to be about ten times slower than one local core, so the local 95th
percentile must be at most 100 ms for the 1-second target.
"""

from __future__ import annotations

import random
import statistics
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

from travelcheck_api.app import create_app
from travelcheck_api.settings import Limits, Settings

LOCAL_P95_MAX_MS = 100.0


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

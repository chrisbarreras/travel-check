"""Post-deploy check of the live API (specs/006 FR-021, SC-008, research R8).

    uv run python scripts/smoke.py https://<service>.onrender.com

It waits while the free tier wakes and the new image starts (up to 10 minutes), then
checks the health, one showcase route and one route outside the showcase, each with the
data version recorded in api/data.lock.json, then the search (specs/007): the airport list,
a lookup of the showcase route's first itinerary by its usual numbers, which must find it,
and a number that is not in the data; then the two-stop trips (specs/010): their airports, one
pair, and a lookup of its first trip by its usual numbers. It prints each response time.
"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
from flight_pipeline.api_models import (
    AirportList,
    ApiRoute,
    DataVersion,
    Health,
    Lookup,
    PairCoverage,
    RouteList,
    TwoStopLookup,
    TwoStopRoute,
)

LOCK = Path(__file__).resolve().parents[1] / "data.lock.json"


class SmokeError(RuntimeError):
    pass


def expected_version(lock: Path = LOCK) -> DataVersion:
    return DataVersion.model_validate(json.loads(lock.read_text(encoding="utf-8"))["data_version"])


def wait_until_up(
    client: httpx.Client,
    expected: DataVersion | None = None,
    *,
    commit: str | None = None,
    limit_s: float = 180.0,
    pause_s: float = 5.0,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> Health:
    started = clock()
    while True:
        try:
            r = client.get("/v1/health")
            if r.status_code == 200:
                health = Health.model_validate(r.json())
                # After a deploy the previous image answers until the new one is up: wait for
                # the new image's commit and the expected data.
                same_data = expected is None or health.data_version == expected
                same_image = commit is None or health.image_commit == commit
                if same_data and same_image:
                    return health
        except httpx.HTTPError:
            pass
        if clock() - started > limit_s:
            wanted = f" with data version {expected.header()}" if expected else ""
            wanted += f" from commit {commit[:12]}" if commit else ""
            raise SmokeError(f"the service did not become healthy{wanted} within {limit_s:.0f} s")
        sleep(pause_s)


def timed(client: httpx.Client, path: str) -> tuple[Any, float]:
    started = time.perf_counter()
    r = client.get(path)
    elapsed = time.perf_counter() - started
    if r.status_code != 200:
        raise SmokeError(f"{path}: HTTP {r.status_code}")
    return r.json(), elapsed


def run(
    client: httpx.Client, expected: DataVersion, commit: str | None = None, **wait: Any
) -> list[str]:
    """Every check, in order; raises SmokeError on the first failure. Returns report lines."""
    wait_until_up(client, expected, commit=commit, **wait)
    lines = [f"health ok, data version {expected.header()}"]
    routes_body, t = timed(client, "/v1/routes")
    routes = RouteList.model_validate(routes_body)
    lines.append(f"/v1/routes: {len(routes.routes)} routes in {t * 1000:.0f} ms")
    other = next((r.route_id for r in routes.routes if not r.showcase), None)
    if other is None:
        raise SmokeError("no route outside the showcase is listed")
    # Whichever example comes first: the examples change with the data.
    example = next((r.route_id for r in routes.routes if r.showcase), None)
    if example is None:
        raise SmokeError("no showcase route is listed")
    first_id, numbers = "", ""
    for route_id in (example, other):
        body, t = timed(client, f"/v1/routes/{route_id}")
        api = ApiRoute.model_validate(body)
        if api.data_version != expected or api.route.route_id != route_id:
            raise SmokeError(f"{route_id}: wrong route or data version")
        lines.append(
            f"/v1/routes/{route_id}: {len(api.route.itineraries)} itineraries in {t * 1000:.0f} ms"
        )
        if route_id == example:
            first = api.route.itineraries[0]
            first_id = first.itinerary_id
            numbers = ",".join(leg.flight_number for leg in first.find.legs)
    body, t = timed(client, "/v1/airports")
    airports = AirportList.model_validate(body)
    if airports.data_version != expected:
        raise SmokeError("/v1/airports: wrong data version")
    lines.append(f"/v1/airports: {len(airports.airports)} airports in {t * 1000:.0f} ms")
    body, t = timed(client, f"/v1/lookup?flights={numbers}")
    found = Lookup.model_validate(body)
    if found.outcome != "found" or first_id not in {m.itinerary_id for m in found.matches}:
        raise SmokeError(f"/v1/lookup {numbers}: did not find {first_id}")
    if not all(r.legs for r in found.records):
        raise SmokeError(f"/v1/lookup {numbers}: a flight's own record is missing (specs/008)")
    lines.append(f"/v1/lookup?flights={numbers}: found in {t * 1000:.0f} ms")
    body, t = timed(client, "/v1/lookup?flights=ZZ9999")
    if Lookup.model_validate(body).outcome != "number_not_in_data":
        raise SmokeError("/v1/lookup ZZ9999: expected number_not_in_data")
    lines.append(f"/v1/lookup?flights=ZZ9999: not in the data, in {t * 1000:.0f} ms")
    # Coverage must agree with the route list, whatever the data holds: a route may be covered
    # in one direction only, or in both.
    listed = {r.route_id for r in routes.routes}
    origin, dest = example.split("-")
    body, t = timed(client, f"/v1/coverage/{dest}-{origin}")
    pair = PairCoverage.model_validate(body)
    if (pair.covered, pair.reverse_covered) != (f"{dest}-{origin}" in listed, True):
        raise SmokeError(f"/v1/coverage/{dest}-{origin}: differs from the route list")
    lines.append(f"/v1/coverage/{dest}-{origin}: agrees with the routes, in {t * 1000:.0f} ms")
    body, t = timed(client, "/v1/two-stop/airports")
    reached = AirportList.model_validate(body)
    start = next((a for a in reached.airports if a.destinations), None)
    if start is None:
        raise SmokeError("/v1/two-stop/airports: no two-stop trips")
    lines.append(f"/v1/two-stop/airports: {len(reached.airports)} airports in {t * 1000:.0f} ms")
    path = f"/v1/two-stop/routes/{start.code}-{start.destinations[0]}"
    body, t = timed(client, path)
    route = TwoStopRoute.model_validate(body)
    if not route.trips or route.data_version != expected:
        raise SmokeError(f"{path}: no trips, or the wrong data version")
    lines.append(f"{path}: {route.total} trips in {t * 1000:.0f} ms")
    trip = route.trips[0]
    path = f"/v1/two-stop/lookup?flights={','.join(leg.flight_number for leg in trip.legs)}"
    body, t = timed(client, path)
    matches = TwoStopLookup.model_validate(body).matches
    if trip.itinerary_id not in {m.trip.itinerary_id for m in matches}:
        raise SmokeError(f"{path}: did not find {trip.itinerary_id}")
    lines.append(f"{path}: found in {t * 1000:.0f} ms")
    return lines


def main(argv: list[str]) -> int:
    if len(argv) not in (1, 2):
        print("usage: smoke.py <base url> [<image commit>]", file=sys.stderr)
        return 2
    commit = argv[1] if len(argv) == 2 else None
    with httpx.Client(base_url=argv[0].rstrip("/"), timeout=30.0) as client:
        try:
            for line in run(client, expected_version(), commit, limit_s=600.0, pause_s=10.0):
                print(line)
        except SmokeError as exc:
            print(f"smoke check failed: {exc}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

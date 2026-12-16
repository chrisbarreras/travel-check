"""GET /v1/airports (specs/007-route-search contracts/api.md, FR-001, research R8)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from flight_pipeline.api_models import AirportList


def test_airports_are_the_covered_ends_with_their_arrivals(client: TestClient) -> None:
    r = client.get("/v1/airports")
    assert r.status_code == 200
    body = AirportList.model_validate_json(r.content)
    listed = client.get("/v1/routes").json()["routes"]
    routes = [(x["origin"], x["dest"]) for x in listed]
    pairs = {(a.code, d) for a in body.airports for d in a.destinations}
    assert pairs == {(str(o), str(d)) for o, d in routes}
    ends = {str(c) for row in routes for c in row}
    assert {a.code for a in body.airports} == ends
    lit = next(a for a in body.airports if a.code == "LIT")
    assert lit.city == "Little Rock"
    assert "LGA" in lit.destinations
    assert r.headers["X-Data-Version"]


def test_airports_are_cached_and_revalidated(client: TestClient) -> None:
    first = client.get("/v1/airports", headers={"Accept-Encoding": "identity"})
    etag = first.headers["ETag"]
    assert first.headers["Cache-Control"] == "public, max-age=3600"
    again = client.get(
        "/v1/airports", headers={"Accept-Encoding": "identity", "If-None-Match": etag}
    )
    assert again.status_code == 304
    assert again.content == b""
    zipped = client.get("/v1/airports", headers={"Accept-Encoding": "gzip"})
    assert zipped.headers["Content-Encoding"] == "gzip"
    assert zipped.headers["ETag"] != etag


def test_airports_count_as_other_requests(client: TestClient) -> None:
    # Route documents have their own, lower limit; 40 airport requests stay within the
    # "other" limit of 120 a minute (the route limit is 30).
    for _ in range(40):
        assert client.get("/v1/airports").status_code == 200

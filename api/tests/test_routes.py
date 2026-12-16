"""Route, route-list and itinerary endpoints (specs/006 contracts/api.md, FR-005, FR-010)."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from flight_pipeline.api_models import ApiError, ApiItinerary, ApiRoute, RouteList
from flight_pipeline.showcase.models import RouteFile
from flight_pipeline.showcase.publish import stable_bytes

from tests.fixtures.build_fixture import (
    EXTENDED_SHOWCASE,
    EXTRA_ITINERARY,
    SHOWCASE,
    SYNTHETIC_ROUTE,
    THIN_ITINERARY,
)

SHOWCASE_IDS = sorted(p.stem for p in (SHOWCASE / "routes").glob("*.json"))


def test_route_list_has_identities_only(client: TestClient) -> None:
    r = client.get("/v1/routes")
    assert r.status_code == 200
    listed = RouteList.model_validate(r.json())
    ids = [x.route_id for x in listed.routes]
    assert ids == sorted(ids)
    assert len(ids) == 22  # 12 showcase and 10 synthetic routes (specs/008 adds HNL-SFO, SMF-BOS)
    assert SYNTHETIC_ROUTE in ids
    assert {x.route_id for x in listed.routes if x.showcase} == set(SHOWCASE_IDS)
    assert "itineraries" not in r.text  # no documents in the list (FR-011)


@pytest.mark.parametrize("route_id", SHOWCASE_IDS)
def test_showcase_route_contains_the_committed_file(client: TestClient, route_id: str) -> None:
    """FR-004: every itinerary, comparison and note of the file is identical in the document,
    which may list more itineraries (a file shows at most 12)."""
    r = client.get(f"/v1/routes/{route_id}")
    assert r.status_code == 200
    doc = ApiRoute.model_validate(r.json()).route
    committed = RouteFile.model_validate_json(
        (SHOWCASE / "routes" / f"{route_id}.json").read_bytes()
    )
    ours = {i.itinerary_id: i for i in doc.itineraries}
    for it in committed.itineraries:
        assert stable_bytes(ours[it.itinerary_id]) == stable_bytes(it)
    assert doc.comparisons == committed.comparisons
    assert all(n in doc.disruption_notes for n in committed.disruption_notes)
    extra = set(ours) - {i.itinerary_id for i in committed.itineraries}
    assert extra == ({EXTRA_ITINERARY} if route_id == EXTENDED_SHOWCASE else set())


def test_route_is_served_gzip_with_cache_headers(client: TestClient) -> None:
    r = client.get("/v1/routes/LIT-LGA", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200
    assert r.headers["content-encoding"] == "gzip"
    assert r.headers["content-type"].startswith("application/json")
    assert r.headers["cache-control"] == "public, max-age=3600"
    body = r.content  # httpx decodes gzip transparently
    sha = hashlib.sha256(body).hexdigest()
    assert r.headers["etag"] == f'"{sha}-gz"'  # each representation has its own tag
    plain = client.get("/v1/routes/LIT-LGA", headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in plain.headers
    assert plain.headers["etag"] == f'"{sha}"'
    assert plain.content == body
    refused = client.get("/v1/routes/LIT-LGA", headers={"Accept-Encoding": "gzip;q=0"})
    assert "content-encoding" not in refused.headers
    for accepted in ("*;q=0, gzip", "GZIP;Q=1", "br, *"):
        r2 = client.get("/v1/routes/LIT-LGA", headers={"Accept-Encoding": accepted})
        assert r2.headers.get("content-encoding") == "gzip", accepted


def test_route_ids_are_upper_cased(client: TestClient) -> None:
    r = client.get("/v1/routes/lit-lga")
    assert r.status_code == 200
    assert ApiRoute.model_validate(r.json()).route.route_id == "LIT-LGA"


def test_non_showcase_route_has_every_itinerary(client: TestClient) -> None:
    r = client.get(f"/v1/routes/{SYNTHETIC_ROUTE}")
    api = ApiRoute.model_validate(r.json())
    assert api.route.comparisons == []
    thin = next(i for i in api.route.itineraries if i.itinerary_id == THIN_ITINERARY)
    assert thin.result.status == "insufficient_data"
    assert thin.result.rate is None


@pytest.mark.parametrize(
    "route_id", ["LITLGA", "LIT-LIT", "LI-LGA", "LIT-LGA-X", "L!T-LGA", "LIT-LGA%0A"]
)
def test_malformed_route_is_400(client: TestClient, route_id: str) -> None:
    r = client.get(f"/v1/routes/{route_id}")
    assert r.status_code == 400
    err = ApiError.model_validate(r.json())
    assert err.error == "bad_request"
    assert "LIT-LGA" in err.message
    assert r.headers["cache-control"] == "no-store"


def test_reverse_direction_is_reported(client: TestClient) -> None:
    r = client.get("/v1/routes/LGA-LIT")
    assert r.status_code == 404
    err = ApiError.model_validate(r.json())
    assert (err.error, err.reverse_route_id) == ("reverse_covered", "LIT-LGA")


def test_uncovered_route_names_the_period(client: TestClient) -> None:
    r = client.get("/v1/routes/SEA-MIA")
    assert r.status_code == 404
    err = ApiError.model_validate(r.json())
    assert err.error == "not_covered"
    assert "July 2024 to June 2025" in err.message


def test_itinerary_endpoint(client: TestClient) -> None:
    route = ApiRoute.model_validate(client.get("/v1/routes/LIT-LGA").json()).route
    first = route.itineraries[0]
    r = client.get(f"/v1/routes/LIT-LGA/itineraries/{first.itinerary_id}")
    assert r.status_code == 200
    api = ApiItinerary.model_validate(r.json())
    assert api.itinerary == first
    assert (api.route_id, api.period) == ("LIT-LGA", route.period)


def test_itinerary_of_another_route_is_not_found(client: TestClient) -> None:
    other = ApiRoute.model_validate(client.get("/v1/routes/COS-LGA").json()).route
    r = client.get(f"/v1/routes/LIT-LGA/itineraries/{other.itineraries[0].itinerary_id}")
    assert r.status_code == 404
    assert ApiError.model_validate(r.json()).error == "not_found"


def test_itinerary_route_errors_follow_the_route_rules(client: TestClient) -> None:
    assert client.get("/v1/routes/LGA-LIT/itineraries/x").status_code == 404
    assert client.get("/v1/routes/bad/itineraries/x").status_code == 400


def test_same_request_same_bytes(client: TestClient) -> None:
    a = client.get("/v1/routes/IAH-SFO").content
    b = client.get("/v1/routes/IAH-SFO").content
    assert a == b


def test_document_is_stored_compressed(fixture_db: Path) -> None:
    from travelcheck_api.store import Store

    store = Store.open(fixture_db)
    try:
        gz = store.document_gz("LIT-LGA")
        assert gz is not None
        assert json.loads(gzip.decompress(gz))["route"]["route_id"] == "LIT-LGA"
    finally:
        store.close()

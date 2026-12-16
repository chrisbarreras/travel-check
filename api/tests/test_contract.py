"""Every response validates against the committed OpenAPI document (contracts/api.md)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from scripts.openapi import TARGET

SPEC: dict[str, Any] = json.loads(TARGET.read_text(encoding="utf-8"))


def check(name: str, body: Any) -> None:
    schema = {"$ref": f"#/components/schemas/{name}", "components": SPEC["components"]}
    errors = sorted(Draft202012Validator(schema).iter_errors(body), key=str)
    assert not errors, errors[0].message


@pytest.mark.parametrize(
    ("path", "status", "model"),
    [
        ("/v1/health", 200, "Health"),
        ("/v1/routes", 200, "RouteList"),
        ("/v1/routes/LIT-LGA", 200, "ApiRoute"),
        ("/v1/routes/LIT-BOS", 200, "ApiRoute"),
        ("/v1/routes/bad", 400, "ApiError"),
        ("/v1/routes/LGA-LIT", 404, "ApiError"),
        ("/v1/routes/SEA-MIA", 404, "ApiError"),
        ("/v1/routes/LIT-LGA/itineraries/none", 404, "ApiError"),
        ("/v1/airports", 200, "AirportList"),
        ("/v1/lookup?flights=DL1565,DL557", 200, "Lookup"),
        ("/v1/lookup?flights=DL1565,DL557&date=2024-09-15", 200, "Lookup"),
        ("/v1/lookup?flights=DL1565,DL557&date=2026-03-14", 200, "Lookup"),
        ("/v1/lookup?flights=DL8001,DL8002&date=2025-04-27", 200, "Lookup"),
        ("/v1/lookup?flights=DL4444,DL557", 200, "Lookup"),
        ("/v1/lookup?flights=AF3584", 200, "Lookup"),
        ("/v1/lookup?flights=DL1565", 200, "Lookup"),
        ("/v1/lookup?flights=nope", 400, "ApiError"),
        ("/v1/lookup?flights=DL7031,DL7032", 200, "Lookup"),
        ("/v1/lookup?flights=DL7071", 200, "Lookup"),
        ("/v1/routes/LIT-BOS/small-samples", 200, "SmallSamples"),
        ("/v1/routes/LGA-LIT/small-samples", 404, "ApiError"),
        ("/v1/coverage/LIT-SEA", 200, "PairCoverage"),
        ("/v1/coverage/LGA-LIT", 200, "PairCoverage"),
        ("/v1/coverage/nope", 400, "ApiError"),
    ],
)
def test_responses_follow_the_contract(
    client: TestClient, path: str, status: int, model: str
) -> None:
    r = client.get(path)
    assert r.status_code == status
    check(model, r.json())


def test_itinerary_response_follows_the_contract(client: TestClient) -> None:
    route = client.get("/v1/routes/LIT-LGA").json()["route"]
    iid = route["itineraries"][0]["itinerary_id"]
    r = client.get(f"/v1/routes/LIT-LGA/itineraries/{iid}")
    check("ApiItinerary", r.json())


def test_every_path_is_documented() -> None:
    assert set(SPEC["paths"]) >= {
        "/v1/health",
        "/v1/routes",
        "/v1/routes/{route_id}",
        "/v1/routes/{route_id}/itineraries/{itinerary_id}",
        "/v1/routes/{route_id}/itineraries/{itinerary_id}/rate",
        "/v1/airports",
        "/v1/lookup",
        "/v1/routes/{route_id}/small-samples",
        "/v1/coverage/{pair}",
    }


def test_rate_response_follows_the_contract(client: TestClient) -> None:
    route = client.get("/v1/routes/LIT-LGA").json()["route"]
    iid = route["itineraries"][0]["itinerary_id"]
    r = client.get(f"/v1/routes/LIT-LGA/itineraries/{iid}/rate?transfer=45")
    check("TransferRate", r.json())
    bad = client.get(f"/v1/routes/LIT-LGA/itineraries/{iid}/rate?transfer=500")
    check("ApiError", bad.json())

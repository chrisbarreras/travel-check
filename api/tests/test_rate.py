"""The transfer-time rate (specs/006 US4, FR-006, FR-007; contracts/api.md)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from flight_pipeline.api_models import ApiError, ApiRoute, TransferRate

from tests.fixtures.build_fixture import REPO, SYNTHETIC_ROUTE, THIN_ITINERARY
from travelcheck_api.rates import transfer_rate

CASES: list[dict[str, Any]] = json.loads(
    (REPO / "shared" / "test-cases" / "slack-feasibility.json").read_text(encoding="utf-8")
)["cases"]


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_shared_cases(case: dict[str, Any]) -> None:
    """The same file the pipeline and the browser run (constitution II)."""
    got = transfer_rate(
        case["slack_min"],
        case["outcome"],
        transfer_min=case["transfer_min"],
        boarding_cutoff_min=case["boarding_cutoff_min"],
        min_sample_days=case["min_sample_days"],
    )
    assert {
        "paired_days": got.paired_days,
        "count_feasible": got.count_feasible,
        "status": got.status,
        "rate": got.rate,
    } == case["expected"]


def route(client: TestClient, route_id: str = "LIT-LGA") -> ApiRoute:
    return ApiRoute.model_validate(client.get(f"/v1/routes/{route_id}").json())


def test_rate_endpoint_matches_the_daily_series(client: TestClient) -> None:
    doc = route(client)
    it = doc.route.itineraries[0]
    for transfer in (0, 15, 30, 45, 60, 90, 240):
        r = client.get(f"/v1/routes/LIT-LGA/itineraries/{it.itinerary_id}/rate?transfer={transfer}")
        assert r.status_code == 200
        rate = TransferRate.model_validate(r.json())
        expected = transfer_rate(
            it.daily.slack_min,
            it.daily.outcome,
            transfer_min=transfer,
            boarding_cutoff_min=15,
            min_sample_days=30,
        )
        assert (rate.paired_days, rate.count_feasible, rate.status, rate.rate) == (
            expected.paired_days,
            expected.count_feasible,
            expected.status,
            expected.rate,
        )
        assert (rate.transfer_min, rate.boarding_cutoff_min) == (transfer, 15)
        assert rate.period == doc.route.period
        assert rate.data_version == doc.data_version


def test_default_transfer_reproduces_the_published_rate(client: TestClient) -> None:
    for it in route(client).route.itineraries:
        r = client.get(
            f"/v1/routes/LIT-LGA/itineraries/{it.itinerary_id}/rate"
            f"?transfer={it.min_connection_min}"
        )
        rate = TransferRate.model_validate(r.json())
        assert (rate.count_feasible, rate.paired_days, rate.rate) == (
            it.result.count_feasible,
            it.result.paired_days,
            it.result.rate,
        )


def test_thin_itinerary_has_no_rate(client: TestClient) -> None:
    r = client.get(f"/v1/routes/{SYNTHETIC_ROUTE}/itineraries/{THIN_ITINERARY}/rate?transfer=30")
    rate = TransferRate.model_validate(r.json())
    assert (rate.status, rate.rate, rate.paired_days) == ("insufficient_data", None, 10)


@pytest.mark.parametrize(
    "transfer", ["", "-1", "241", "30.5", "abc", "%C2%B2", "%D9%A3%D9%A0", "0030"]
)
def test_bad_transfer_is_400(client: TestClient, transfer: str) -> None:
    it = route(client).route.itineraries[0]
    r = client.get(f"/v1/routes/LIT-LGA/itineraries/{it.itinerary_id}/rate?transfer={transfer}")
    assert r.status_code == 400
    err = ApiError.model_validate(r.json())
    assert "0 to 240" in err.message


def test_missing_transfer_is_400(client: TestClient) -> None:
    it = route(client).route.itineraries[0]
    r = client.get(f"/v1/routes/LIT-LGA/itineraries/{it.itinerary_id}/rate")
    assert r.status_code == 400


def test_rate_route_and_itinerary_errors(client: TestClient) -> None:
    assert client.get("/v1/routes/LGA-LIT/itineraries/x/rate?transfer=30").status_code == 404
    assert client.get("/v1/routes/LIT-LGA/itineraries/x/rate?transfer=30").status_code == 404

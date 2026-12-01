"""API envelope models (specs/006-risk-api data-model.md, research R4, R6)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from flight_pipeline.api_models import (
    ApiError,
    ApiRoute,
    CoveredRoute,
    DataVersion,
    RouteList,
    TransferRate,
)
from flight_pipeline.showcase.models import AirportInfo, DataPeriod, RouteFile

REPO = Path(__file__).resolve().parents[3]
SHOWCASE = REPO / "site-data" / "showcase"
SHA = "a" * 64
VERSION: dict[str, Any] = {
    "code_version": "0.1.0",
    "git_commit": "abc123",
    "config_sha256": SHA,
    "notes_sha256": SHA,
}
PERIOD: dict[str, Any] = {
    "start": "2024-07-01",
    "end": "2025-06-30",
    "db1b_quarters": ["2024-3"],
}


def route_file(route_id: str = "LIT-LGA") -> RouteFile:
    return RouteFile.model_validate_json((SHOWCASE / "routes" / f"{route_id}.json").read_bytes())


def airports_for(route: RouteFile) -> list[dict[str, Any]]:
    index = json.loads((SHOWCASE / "index.json").read_text(encoding="utf-8"))
    origin, dest = route.route_id.split("-")
    codes = {origin, dest} | {i.hub for i in route.itineraries}
    return [a for a in index["airports"] if a["code"] in codes]


# --- DataVersion ---------------------------------------------------------------------


@pytest.mark.parametrize("field", ["config_sha256", "notes_sha256"])
@pytest.mark.parametrize("bad", ["abc", "g" * 64, "A" * 64])
def test_data_version_needs_lowercase_sha256(field: str, bad: str) -> None:
    with pytest.raises(ValidationError, match=field):
        DataVersion.model_validate({**VERSION, field: bad})


def test_data_versions_equal_only_when_all_fields_equal() -> None:
    a = DataVersion.model_validate(VERSION)
    assert a == DataVersion.model_validate(VERSION)
    assert a != DataVersion.model_validate({**VERSION, "notes_sha256": "b" * 64})


# --- CoveredRoute and RouteList ------------------------------------------------------


def covered(route_id: str = "LIT-LGA", **kw: Any) -> dict[str, Any]:
    origin, _, dest = route_id.partition("-")
    return {
        "route_id": route_id,
        "origin": origin,
        "dest": dest,
        "itinerary_count": 3,
        "showcase": False,
        **kw,
    }


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (covered(route_id="LITLGA", origin="LIT", dest="LGA"), "route_id"),
        (covered(route_id="lit-lga", origin="LIT", dest="LGA"), "route_id"),
        (covered(origin="LGA"), "origin"),
        (covered(dest="SFO"), "dest"),
        (covered(route_id="LGA-LGA"), "differ"),
        (covered(itinerary_count=0), "itinerary_count"),
    ],
)
def test_covered_route_rules(data: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        CoveredRoute.model_validate(data)


def test_route_list_sorted_and_unique() -> None:
    base = {"data_version": VERSION, "period": PERIOD}
    RouteList.model_validate({**base, "routes": [covered("ATL-LAX"), covered("LIT-LGA")]})
    with pytest.raises(ValidationError, match="sorted"):
        RouteList.model_validate({**base, "routes": [covered("LIT-LGA"), covered("ATL-LAX")]})
    with pytest.raises(ValidationError, match="once"):
        RouteList.model_validate({**base, "routes": [covered("LIT-LGA"), covered("LIT-LGA")]})


# --- ApiRoute ------------------------------------------------------------------------


def test_api_route_accepts_exact_airports() -> None:
    route = route_file()
    api = ApiRoute.model_validate(
        {"data_version": VERSION, "route": route, "airports": airports_for(route)}
    )
    assert api.route == route


def test_api_route_airports_must_be_exact_and_sorted() -> None:
    route = route_file()
    airports = airports_for(route)
    extra = AirportInfo(code="ZZZ", name="Nowhere", city="Nowhere", lat=0.0, lon=0.0)
    for bad, message in (
        (airports[1:], "airports"),
        ([*airports, extra.model_dump()], "airports"),
        (list(reversed(airports)), "sorted"),
    ):
        with pytest.raises(ValidationError, match=message):
            ApiRoute.model_validate({"data_version": VERSION, "route": route, "airports": bad})


# --- TransferRate --------------------------------------------------------------------


def transfer(**kw: Any) -> dict[str, Any]:
    return {
        "data_version": VERSION,
        "route_id": "LIT-LGA",
        "itinerary_id": "x",
        "transfer_min": 45,
        "boarding_cutoff_min": 15,
        "paired_days": 40,
        "count_feasible": 30,
        "status": "ok",
        "rate": 0.75,
        "period": PERIOD,
        "definition_key": "connection_feasibility",
        **kw,
    }


def test_transfer_rate_valid() -> None:
    assert TransferRate.model_validate(transfer()).rate == 0.75
    TransferRate.model_validate(
        transfer(status="insufficient_data", rate=None, paired_days=5, count_feasible=4)
    )


@pytest.mark.parametrize(
    ("kw", "message"),
    [
        ({"transfer_min": -1}, "transfer_min"),
        ({"transfer_min": 241}, "transfer_min"),
        ({"count_feasible": 41}, "count_feasible"),
        ({"status": "insufficient_data"}, "rate"),
        ({"rate": None}, "rate"),
        ({"rate": 0.5}, "rate"),
        ({"status": "maybe"}, "status"),
    ],
)
def test_transfer_rate_rules(kw: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        TransferRate.model_validate(transfer(**kw))


# --- ApiError ------------------------------------------------------------------------


def test_api_error_fields_only_for_their_kind() -> None:
    ApiError.model_validate(
        {"error": "reverse_covered", "message": "m", "reverse_route_id": "LGA-LIT"}
    )
    ApiError.model_validate({"error": "too_many_requests", "message": "m", "retry_after_s": 30})
    for data, message in (
        ({"error": "reverse_covered", "message": "m"}, "reverse_route_id"),
        ({"error": "not_covered", "message": "m", "reverse_route_id": "LGA-LIT"}, "reverse"),
        ({"error": "too_many_requests", "message": "m"}, "retry_after_s"),
        ({"error": "bad_request", "message": "m", "retry_after_s": 3}, "retry_after_s"),
        ({"error": "teapot", "message": "m"}, "error"),
        ({"error": "bad_request", "message": ""}, "message"),
    ):
        with pytest.raises(ValidationError, match=message):
            ApiError.model_validate(data)


def test_period_model_is_the_phase1_one() -> None:
    assert TransferRate.model_fields["period"].annotation is DataPeriod


def test_transfer_range_ends_at_the_configured_maximum_layover() -> None:
    """data-model.md: transfer times run up to itineraries.max_layover_min (review round 4)."""
    from flight_pipeline.api_models import TRANSFER_MAX_MIN
    from flight_pipeline.config import load_config

    cfg = load_config(REPO / "config" / "phase1.toml")
    assert cfg.itineraries.max_layover_min == TRANSFER_MAX_MIN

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
SHOWCASE = REPO / "shared" / "test-cases" / "showcase"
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


# --- Search models (specs/007-route-search data-model.md) ------------------------------

from flight_pipeline.api_models import (  # noqa: E402
    AirportList,
    CoveredAirport,
    FlightRef,
    Lookup,
    LookupMatch,
    MatchedLeg,
)


def covered_airport(code: str = "LIT", destinations: list[str] | None = None) -> dict[str, Any]:
    return {
        "code": code,
        "name": f"{code} airport",
        "city": f"{code} city",
        "destinations": ["LGA"] if destinations is None else destinations,
    }


def test_covered_airport_destinations_sorted_unique_and_not_itself() -> None:
    CoveredAirport.model_validate(covered_airport(destinations=["BOS", "LGA"]))
    CoveredAirport.model_validate(covered_airport(destinations=[]))
    for bad in (["LGA", "BOS"], ["LGA", "LGA"], ["LIT"]):
        with pytest.raises(ValidationError, match="destinations"):
            CoveredAirport.model_validate(covered_airport(destinations=bad))


def test_airport_list_sorted_unique_and_closed() -> None:
    good = [covered_airport("LGA", []), covered_airport("LIT", ["LGA"])]
    AirportList.model_validate({"data_version": VERSION, "period": PERIOD, "airports": good})
    for bad in (
        list(reversed(good)),
        [good[0], good[0], good[1]],
        [covered_airport("LIT", ["LGA"])],  # LGA not listed
    ):
        with pytest.raises(ValidationError, match="airports"):
            AirportList.model_validate({"data_version": VERSION, "period": PERIOD, "airports": bad})


@pytest.mark.parametrize(
    ("airline", "number", "ok"),
    [
        ("DL", 988, True),
        ("9E", 1, True),
        ("dl", 988, False),
        ("DAL", 9, False),
        ("DL", 0, False),
        ("DL", 10000, False),
    ],
)
def test_flight_ref_fields(airline: str, number: int, ok: bool) -> None:
    data = {"airline": airline, "number": number, "in_data": True}
    if ok:
        assert FlightRef.model_validate(data).code() == f"{airline}{number}"
    else:
        with pytest.raises(ValidationError):
            FlightRef.model_validate(data)


def test_matched_leg_share_must_be_positive() -> None:
    MatchedLeg.model_validate({"role": "inbound", "flight_number": "DL988", "share_of_days": 1.0})
    with pytest.raises(ValidationError, match="share_of_days"):
        MatchedLeg.model_validate(
            {"role": "inbound", "flight_number": "DL988", "share_of_days": 0.0}
        )


RATE_OK: dict[str, Any] = {
    "status": "ok",
    "rate": 0.75,
    "paired_days": 40,
    "count_feasible": 30,
    "definition": "connection_feasibility",
}
LEGS: list[dict[str, Any]] = [
    {"role": "inbound", "flight_number": "DL988", "share_of_days": 1.0},
    {"role": "outbound", "flight_number": "DL1497", "share_of_days": 0.5},
]


def match(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "route_id": "LIT-LGA",
        "itinerary_id": "LIT-ATL-LGA:DL0988+DL1497",
        "origin": "LIT",
        "hub": "ATL",
        "dest": "LGA",
        "airline": "DL",
        "airline_out": "DL",
        "dep_local_min": 360,
        "arr_local_min": 720,
        "layover_min": 60,
        "result": RATE_OK,
        "legs": LEGS,
        "on_date": None,
        "numbers_on_date": None,
        "month": None,
        "small_sample": None,
    }
    return {**base, **over}


def test_lookup_match_ends_and_legs() -> None:
    LookupMatch.model_validate(match())
    LookupMatch.model_validate(match(legs=[LEGS[1]]))
    with pytest.raises(ValidationError, match="route_id"):
        LookupMatch.model_validate(match(route_id="LIT-BOS"))
    with pytest.raises(ValidationError, match="hub"):
        LookupMatch.model_validate(match(hub="LIT"))
    with pytest.raises(ValidationError, match="legs"):
        LookupMatch.model_validate(match(legs=[]))
    with pytest.raises(ValidationError, match="legs"):
        LookupMatch.model_validate(match(legs=[LEGS[1], LEGS[0]]))


MONTH = {"month": "2025-03", "status": "ok", "rate": 0.8, "paired_days": 30, "note_ids": []}


def record(code: str = "DL988", **over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "flight_number": code,
        "origin": "LIT",
        "dest": "ATL",
        "dep_local_min": 360,
        "arr_local_min": 500,
        "scheduled_days": 40,
        "on_time": 30,
        "cancelled": 2,
        "diverted": 0,
        "excluded": 0,
        "status": "ok",
        "on_time_rate": 0.75,
        "small_sample": None,
    }
    return {**base, **over}


def records_for(flights: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "flight": f,
            "legs": [record(f"{f['airline']}{f['number']}")] if f["in_data"] else [],
            "total_legs": 1 if f["in_data"] else 0,
        }
        for f in flights
    ]


def lookup(**over: Any) -> dict[str, Any]:
    if "flights" in over and "records" not in over:
        over["records"] = records_for(over["flights"])
    base: dict[str, Any] = {
        "data_version": VERSION,
        "period": PERIOD,
        "flights": [
            {"airline": "DL", "number": 988, "in_data": True},
            {"airline": "DL", "number": 1497, "in_data": True},
        ],
        "date": None,
        "date_in_period": None,
        "history_month": None,
        "outcome": "found",
        "swapped": False,
        "matches": [match()],
        "total_matches": 1,
        "using_either": [],
        "records": records_for(
            [
                {"airline": "DL", "number": 988, "in_data": True},
                {"airline": "DL", "number": 1497, "in_data": True},
            ]
        ),
        "not_covered": None,
        "alternatives": [],
        "alternatives_total": 0,
    }
    return {**base, **over}


def test_lookup_found_without_date() -> None:
    Lookup.model_validate(lookup())


def test_lookup_flights_one_or_two() -> None:
    one = [{"airline": "DL", "number": 988, "in_data": True}]
    Lookup.model_validate(lookup(flights=one, matches=[match(legs=[LEGS[0]])]))
    for bad in ([], one * 3):
        with pytest.raises(ValidationError, match="flights"):
            Lookup.model_validate(lookup(flights=bad))


def test_lookup_date_fields_agree() -> None:
    Lookup.model_validate(
        lookup(
            date="2025-03-14",
            date_in_period=True,
            matches=[match(on_date="connected", numbers_on_date=True)],
        )
    )
    Lookup.model_validate(
        lookup(
            date="2026-03-14",
            date_in_period=False,
            history_month="2025-03",
            matches=[match(month=MONTH)],
        )
    )
    with pytest.raises(ValidationError, match="date_in_period"):
        Lookup.model_validate(lookup(date="2025-03-14"))
    with pytest.raises(ValidationError, match="date_in_period"):
        Lookup.model_validate(lookup(date_in_period=True))
    with pytest.raises(ValidationError, match="history_month"):
        Lookup.model_validate(
            lookup(date="2026-03-14", date_in_period=False, matches=[match(month=MONTH)])
        )
    with pytest.raises(ValidationError, match="on_date"):
        Lookup.model_validate(lookup(date="2025-03-14", date_in_period=True))
    with pytest.raises(ValidationError, match="month"):
        Lookup.model_validate(
            lookup(date="2026-03-14", date_in_period=False, history_month="2025-03")
        )
    with pytest.raises(ValidationError, match="numbers_on_date"):
        Lookup.model_validate(
            lookup(date="2025-03-14", date_in_period=True, matches=[match(on_date="connected")])
        )


def test_lookup_history_month_must_be_in_period() -> None:
    with pytest.raises(ValidationError, match="history_month"):
        Lookup.model_validate(
            lookup(
                date="2026-03-14",
                date_in_period=False,
                history_month="2026-03",
                matches=[match(month=MONTH)],
            )
        )


def test_lookup_outcomes_and_matches() -> None:
    for outcome in ("number_not_in_data", "no_covered_connection"):
        Lookup.model_validate(lookup(outcome=outcome, matches=[], total_matches=0))
        with pytest.raises(ValidationError, match="matches"):
            Lookup.model_validate(lookup(outcome=outcome))
    with pytest.raises(ValidationError, match="matches"):
        Lookup.model_validate(lookup(matches=[], total_matches=0))
    Lookup.model_validate(
        lookup(
            outcome="no_covered_connection",
            matches=[],
            total_matches=0,
            using_either=[match(legs=[LEGS[0]])],
        )
    )
    with pytest.raises(ValidationError, match="using_either"):
        Lookup.model_validate(lookup(using_either=[match()]))
    with pytest.raises(ValidationError, match="not_on_date"):
        Lookup.model_validate(lookup(outcome="not_on_date"))
    Lookup.model_validate(
        lookup(
            outcome="not_on_date",
            date="2025-03-14",
            date_in_period=True,
            matches=[match(on_date="not_connected", numbers_on_date=True)],
        )
    )


@pytest.mark.parametrize("state", ["connected", "not_counted", "outside_data"])
def test_not_on_date_only_when_no_match_was_scheduled(state: str) -> None:
    day = {"date": "2025-03-14", "date_in_period": True}
    m = match(on_date=state, numbers_on_date=True)
    Lookup.model_validate(lookup(**day, matches=[m]))
    with pytest.raises(ValidationError, match="not_on_date"):
        Lookup.model_validate(lookup(**day, outcome="not_on_date", matches=[m]))


def test_lookup_total_and_cap() -> None:
    with pytest.raises(ValidationError, match="total_matches"):
        Lookup.model_validate(lookup(total_matches=0))
    many = [match(itinerary_id=f"LIT-ATL-LGA:X{i:03d}") for i in range(51)]
    with pytest.raises(ValidationError, match="matches"):
        Lookup.model_validate(lookup(matches=many, total_matches=51))


def test_lookup_matches_are_ordered() -> None:
    low = match(itinerary_id="B", result={**RATE_OK, "rate": 0.5, "count_feasible": 20})
    thin = match(
        itinerary_id="A",
        result={
            **RATE_OK,
            "status": "insufficient_data",
            "rate": None,
            "paired_days": 10,
            "count_feasible": 9,
        },
    )
    Lookup.model_validate(lookup(matches=[match(), low, thin], total_matches=3))
    with pytest.raises(ValidationError, match="order"):
        Lookup.model_validate(lookup(matches=[thin, match()], total_matches=2))


# --- Coverage fallbacks (specs/008-coverage-fallbacks data-model.md) ---------------------

from flight_pipeline.api_models import (  # noqa: E402
    FlightRecord,
    FlightRecords,
    HubPool,
    PairCoverage,
    SmallSample,
    UncoveredPair,
)

SMALL = {"observed_days": 10, "count": 8, "low_tenths": 4, "high_tenths": 10}


def test_small_sample_bounds() -> None:
    SmallSample.model_validate(SMALL)
    for bad in (
        {**SMALL, "count": 11},
        {**SMALL, "low_tenths": 9, "high_tenths": 8},
        {**SMALL, "high_tenths": 11},
    ):
        with pytest.raises(ValidationError):
            SmallSample.model_validate(bad)


def test_flight_record_rate_and_small_sample() -> None:
    FlightRecord.model_validate(record())
    with pytest.raises(ValidationError, match="on_time_rate"):
        FlightRecord.model_validate(record(on_time_rate=0.5))
    with pytest.raises(ValidationError, match="on_time_rate"):
        FlightRecord.model_validate(record(status="insufficient_data"))
    with pytest.raises(ValidationError, match="exceed"):
        FlightRecord.model_validate(record(cancelled=20))
    thin = record(
        scheduled_days=10,
        on_time=8,
        cancelled=0,
        status="insufficient_data",
        on_time_rate=None,
        small_sample=SMALL,
    )
    FlightRecord.model_validate(thin)
    with pytest.raises(ValidationError, match="small_sample"):
        FlightRecord.model_validate({**thin, "on_time": 7})
    with pytest.raises(ValidationError, match="small_sample"):
        FlightRecord.model_validate(record(small_sample=SMALL))


def test_flight_records_legs() -> None:
    f = {"airline": "DL", "number": 988, "in_data": True}
    FlightRecords.model_validate({"flight": f, "legs": [record()], "total_legs": 3})
    with pytest.raises(ValidationError, match="empty"):
        FlightRecords.model_validate({"flight": f, "legs": [], "total_legs": 0})
    with pytest.raises(ValidationError, match="empty"):
        FlightRecords.model_validate(
            {"flight": {**f, "in_data": False}, "legs": [record()], "total_legs": 1}
        )
    with pytest.raises(ValidationError, match="ordered"):
        FlightRecords.model_validate(
            {"flight": f, "legs": [record(dep_local_min=900), record()], "total_legs": 2}
        )
    with pytest.raises(ValidationError, match="this flight"):
        FlightRecords.model_validate({"flight": f, "legs": [record("DL1")], "total_legs": 1})


POOL = {
    "hub": "ATL",
    "band": "45_59",
    "time_of_day": "morning",
    "itineraries": 4,
    "paired_days": 100,
    "count_feasible": 80,
    "status": "ok",
    "rate": 0.8,
}


def test_hub_pool_rate() -> None:
    HubPool.model_validate(POOL)
    HubPool.model_validate({**POOL, "itineraries": 2, "status": "too_few", "rate": None})
    with pytest.raises(ValidationError, match="rate"):
        HubPool.model_validate({**POOL, "rate": 0.5})
    with pytest.raises(ValidationError, match="rate"):
        HubPool.model_validate({**POOL, "status": "too_few"})


def not_covered(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "reason": "not_sold_or_rare",
        "first": record("DL988"),
        "second": record("DL1497", origin="ATL", dest="LGA", dep_local_min=560),
        "hub": "ATL",
        "layover_min": 60,
        "leaves_early_min": None,
        "min_connection_min": 30,
        "max_layover_min": 240,
        "hub_pool": POOL,
    }
    return {**base, **over}


def test_not_covered_reasons_and_facts() -> None:
    UncoveredPair.model_validate(not_covered())
    apart = record("DL1497", origin="SEA", dest="LGA", dep_local_min=560)
    UncoveredPair.model_validate(
        not_covered(
            reason="no_meeting_airport", second=apart, hub=None, layover_min=None, hub_pool=None
        )
    )
    with pytest.raises(ValidationError, match="no_meeting_airport"):
        UncoveredPair.model_validate(not_covered(second=apart))
    UncoveredPair.model_validate(not_covered(reason="no_covered_connections_there", hub_pool=None))
    with pytest.raises(ValidationError, match="hub_pool"):
        UncoveredPair.model_validate(not_covered(reason="layover_outside_limits"))
    with pytest.raises(ValidationError, match="hub must be"):
        UncoveredPair.model_validate(not_covered(hub="DFW"))


def test_lookup_fallback_fields() -> None:
    nc = not_covered()
    Lookup.model_validate(
        lookup(
            outcome="no_covered_connection",
            matches=[],
            total_matches=0,
            not_covered=nc,
            alternatives=[match()],
            alternatives_total=7,
        )
    )
    with pytest.raises(ValidationError, match="not_covered"):
        Lookup.model_validate(lookup(not_covered=nc))
    with pytest.raises(ValidationError, match="alternatives"):
        Lookup.model_validate(lookup(alternatives=[match()], alternatives_total=1))
    with pytest.raises(ValidationError, match="records"):
        Lookup.model_validate(lookup(records=[]))


def test_lookup_match_small_sample() -> None:
    thin = {
        **RATE_OK,
        "status": "insufficient_data",
        "rate": None,
        "paired_days": 10,
        "count_feasible": 8,
    }
    LookupMatch.model_validate(match(result=thin, small_sample=SMALL))
    with pytest.raises(ValidationError, match="small_sample"):
        LookupMatch.model_validate(match(small_sample=SMALL))


def test_pair_coverage() -> None:
    PairCoverage.model_validate(
        {
            "data_version": VERSION,
            "origin": "LIT",
            "dest": "SEA",
            "covered": False,
            "reverse_covered": False,
            "hubs_from_origin": ["ATL", "DFW"],
            "hubs_to_dest": [],
        }
    )
    with pytest.raises(ValidationError, match="hubs"):
        PairCoverage.model_validate(
            {
                "data_version": VERSION,
                "origin": "LIT",
                "dest": "SEA",
                "covered": False,
                "reverse_covered": False,
                "hubs_from_origin": ["DFW", "ATL"],
                "hubs_to_dest": [],
            }
        )


def test_leaves_before_arrival_has_the_gap_and_no_layover() -> None:
    """specs/008 review round 3."""
    early = {"reason": "leaves_before_arrival", "hub_pool": None}
    UncoveredPair.model_validate(not_covered(**early, layover_min=None, leaves_early_min=209))
    with pytest.raises(ValidationError, match="leaves_early_min"):
        UncoveredPair.model_validate(not_covered(**early, layover_min=None))
    with pytest.raises(ValidationError, match="layover_min"):
        UncoveredPair.model_validate(not_covered(**early, layover_min=1231, leaves_early_min=209))

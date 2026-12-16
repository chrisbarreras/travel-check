"""Coverage fallbacks: small samples, layover bands, flight records, hub pools and reasons
(specs/008-coverage-fallbacks research R1-R4). Expected values are hand-computed."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from flight_pipeline.fallbacks import (
    PARAMETERS,
    band,
    flight_record,
    hub_pool,
    not_covered,
    pool_rows,
    small_sample,
    time_of_day,
    usual_leg,
    wilson_tenths,
)

CASES = json.loads(
    (Path(__file__).resolve().parents[3] / "shared" / "test-cases" / "small-sample.json").read_text(
        encoding="utf-8"
    )
)


@pytest.mark.parametrize(
    "case", CASES["cases"], ids=lambda c: f"{c['count']}of{c['observed_days']}"
)
def test_wilson_tenths_shared_cases(case: dict[str, int]) -> None:
    assert wilson_tenths(case["count"], case["observed_days"]) == (
        case["low_tenths"],
        case["high_tenths"],
    )


def test_small_sample_only_between_floor_and_minimum() -> None:
    assert CASES["floor"] == PARAMETERS.small_sample_floor
    assert CASES["min_sample_days"] == PARAMETERS.min_sample_days
    s = small_sample(8, 10)
    assert s is not None
    assert (s.observed_days, s.count, s.low_tenths, s.high_tenths) == (10, 8, 4, 10)
    assert small_sample(3, 4) is None  # below the floor
    assert small_sample(20, 30) is None  # a rate instead
    assert small_sample(0, 5) is not None


@pytest.mark.parametrize(
    ("minutes", "expected"),
    [
        (0, "lt45"),
        (44, "lt45"),
        (45, "45_59"),
        (59, "45_59"),
        (60, "60_89"),
        (89, "60_89"),
        (90, "90_119"),
        (119, "90_119"),
        (120, "ge120"),
        (240, "ge120"),
    ],
)
def test_band(minutes: int, expected: str) -> None:
    assert band(minutes) == expected


@pytest.mark.parametrize(
    ("minute", "expected"),
    [(0, "morning"), (719, "morning"), (720, "afternoon"), (1080, "evening")],
)
def test_time_of_day(minute: int, expected: str) -> None:
    assert time_of_day(minute) == expected


def test_flight_record_rate_and_small_sample() -> None:
    ok = flight_record(
        "DL988",
        "LIT",
        "ATL",
        360,
        500,
        scheduled=40,
        on_time=30,
        cancelled=2,
        diverted=1,
        excluded=0,
    )
    assert ok.status == "ok"
    assert ok.on_time_rate == 0.75
    assert ok.small_sample is None
    thin = flight_record(
        "DL988",
        "LIT",
        "ATL",
        360,
        500,
        scheduled=12,
        on_time=8,
        cancelled=1,
        diverted=0,
        excluded=2,
    )
    assert thin.status == "insufficient_data"
    assert thin.on_time_rate is None
    assert thin.small_sample is not None
    assert (thin.small_sample.observed_days, thin.small_sample.count) == (10, 8)
    tiny = flight_record(
        "DL988", "LIT", "ATL", 360, 500, scheduled=4, on_time=4, cancelled=0, diverted=0, excluded=0
    )
    assert tiny.small_sample is None


def test_usual_leg_most_days_then_earliest() -> None:
    a = flight_record(
        "DL1", "LIT", "ATL", 600, 700, scheduled=40, on_time=40, cancelled=0, diverted=0, excluded=0
    )
    b = flight_record(
        "DL1", "ATL", "LGA", 400, 600, scheduled=40, on_time=40, cancelled=0, diverted=0, excluded=0
    )
    c = flight_record(
        "DL1", "ATL", "BOS", 300, 500, scheduled=10, on_time=9, cancelled=0, diverted=0, excluded=0
    )
    assert usual_leg([a, b, c]) == b


def test_pool_rows_aggregate_by_hub_band_and_time() -> None:
    rows = [
        # hub, layover, hub arrival, paired, feasible
        ("ATL", 50, 480, 40, 36),
        ("ATL", 55, 600, 20, 10),
        ("ATL", 70, 480, 30, 30),
        ("ATL", 50, 800, 25, 20),
        ("DFW", 50, 480, 10, 5),
        ("ATL", 58, 700, 0, 0),  # no paired days: not pooled
    ]
    got = {(h, b, t): (n, p, f) for h, b, t, n, p, f in pool_rows(rows)}
    assert got == {
        ("ATL", "45_59", "morning"): (2, 60, 46),
        ("ATL", "60_89", "morning"): (1, 30, 30),
        ("ATL", "45_59", "afternoon"): (1, 25, 20),
        ("DFW", "45_59", "morning"): (1, 10, 5),
    }


def test_hub_pool_minimums() -> None:
    ok = hub_pool("ATL", "45_59", "morning", itineraries=3, paired=30, feasible=24)
    assert ok.status == "ok"
    assert ok.rate == 0.8
    assert hub_pool("ATL", "45_59", "morning", itineraries=2, paired=300, feasible=1).status == (
        "too_few"
    )
    assert hub_pool("ATL", "45_59", "morning", itineraries=5, paired=29, feasible=1).rate is None


def _rec(code: str, origin: str, dest: str, dep: int, arr: int):  # type: ignore[no-untyped-def]
    return flight_record(
        code, origin, dest, dep, arr, scheduled=40, on_time=30, cancelled=0, diverted=0, excluded=0
    )


HUBS = ["ATL", "DFW"]


def _pool(hub: str, b: str, t: str):  # type: ignore[no-untyped-def]
    return hub_pool(hub, b, t, itineraries=4, paired=100, feasible=80)  # type: ignore[arg-type]


def test_not_covered_no_meeting_airport() -> None:
    nc = not_covered(
        _rec("DL1", "LIT", "ATL", 360, 500), _rec("DL2", "SEA", "LGA", 600, 900), HUBS, _pool
    )
    assert nc.reason == "no_meeting_airport"
    assert nc.hub is None
    assert nc.layover_min is None


def test_not_covered_hub_not_analyzed() -> None:
    nc = not_covered(
        _rec("DL1", "LIT", "MEM", 360, 500), _rec("DL2", "MEM", "LGA", 560, 800), HUBS, _pool
    )
    assert nc.reason == "hub_not_analyzed"
    assert nc.hub == "MEM"
    assert nc.layover_min == 60
    assert nc.analyzed_hubs == HUBS


@pytest.mark.parametrize(("dep", "layover"), [(520, 20), (800, 300)])
def test_not_covered_layover_outside_limits(dep: int, layover: int) -> None:
    nc = not_covered(
        _rec("DL1", "LIT", "ATL", 360, 500), _rec("DL2", "ATL", "LGA", dep, 1000), HUBS, _pool
    )
    assert nc.reason == "layover_outside_limits"
    assert nc.layover_min == layover


def test_not_covered_overnight_layover_wraps() -> None:
    nc = not_covered(
        _rec("DL1", "LIT", "ATL", 1300, 1400), _rec("DL2", "ATL", "LGA", 20, 200), HUBS, _pool
    )
    assert nc.layover_min == 60
    assert nc.reason == "not_sold_or_rare"


def test_not_covered_not_sold_or_rare_with_pool() -> None:
    nc = not_covered(
        _rec("DL1", "LIT", "ATL", 360, 500), _rec("DL2", "ATL", "LGA", 560, 800), HUBS, _pool
    )
    assert nc.reason == "not_sold_or_rare"
    assert nc.hub_pool is not None
    assert (nc.hub_pool.band, nc.hub_pool.time_of_day) == ("60_89", "morning")

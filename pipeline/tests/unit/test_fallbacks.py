"""Coverage fallbacks: small samples, layover bands, flight records, hub pools and reasons
(specs/008-coverage-fallbacks research R1-R4). Expected values are hand-computed."""

from __future__ import annotations

import json
from collections.abc import Sequence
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


def test_not_covered_no_covered_connections_there() -> None:
    nc = not_covered(
        _rec("DL1", "LIT", "MEM", 360, 500), _rec("DL2", "MEM", "LGA", 560, 800), HUBS, _pool
    )
    assert nc.reason == "no_covered_connections_there"
    assert nc.hub == "MEM"
    assert nc.layover_min == 60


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


# --- Review round 1: the builder's own rules ---------------------------------------------


def test_not_covered_returns_to_origin() -> None:
    nc = not_covered(
        _rec("DL1", "LIT", "ATL", 360, 500), _rec("DL2", "ATL", "LIT", 560, 700), HUBS, _pool
    )
    assert nc.reason == "returns_to_origin"
    assert nc.hub == "ATL"


def test_not_covered_airlines_not_paired() -> None:
    nc = not_covered(
        _rec("DL1", "LIT", "ATL", 360, 500), _rec("UA2", "ATL", "LGA", 560, 800), HUBS, _pool
    )
    assert nc.reason == "airlines_not_paired"
    assert nc.hub_pool is None


def test_partner_pairs_need_the_partner_minimum() -> None:
    # AA and AS are partners (config [itineraries] partners): 35 minutes is under 45.
    nc = not_covered(
        _rec("AA1", "LIT", "ATL", 360, 500), _rec("AS2", "ATL", "SEA", 535, 800), HUBS, _pool
    )
    assert nc.reason == "layover_outside_limits"
    assert nc.min_connection_min == 45
    ok = not_covered(
        _rec("AA1", "LIT", "ATL", 360, 500), _rec("AS2", "ATL", "SEA", 560, 800), HUBS, _pool
    )
    assert ok.reason == "not_sold_or_rare"


def test_parameters_come_from_the_configuration() -> None:
    from flight_pipeline.config import load_config
    from flight_pipeline.fallbacks import parameters_for

    cfg = load_config(Path(__file__).resolve().parents[3] / "config" / "phase1.toml")
    assert parameters_for(cfg) == PARAMETERS  # the committed values
    changed = cfg.model_copy(
        update={
            "search": cfg.search.model_copy(update={"small_sample_floor": 7}),
            "feasibility": cfg.feasibility.model_copy(update={"min_sample_days": 40}),
            "itineraries": cfg.itineraries.model_copy(
                update={"min_connection_by_hub": {"ATL": 40}, "max_layover_min": 200}
            ),
        }
    )
    p = parameters_for(changed)
    assert (p.small_sample_floor, p.min_sample_days, p.max_layover_min) == (7, 40, 200)
    assert p.min_connection_by_hub == {"ATL": 40}


def _flights_con(rows: Sequence[tuple[str, int, str, str, int, int, int, int | None, bool, bool]]):  # type: ignore[no-untyped-def]
    """A flights table: airline, number, origin, dest, dep, arr, scheduled arrival minute of
    the day, actual delay minutes (None: no arrival time), cancelled, diverted."""
    import datetime as dt

    import duckdb

    con = duckdb.connect()
    con.execute(
        "CREATE TABLE flights (marketing_airline VARCHAR, flight_number INTEGER, "
        "origin VARCHAR, dest VARCHAR, sched_dep_local_min INTEGER, sched_arr_local_min INTEGER, "
        "sched_arr_utc TIMESTAMP, actual_arr_utc TIMESTAMP, cancelled BOOLEAN, diverted BOOLEAN)"
    )
    base = dt.datetime(2024, 7, 1, tzinfo=dt.UTC).replace(tzinfo=None)
    for a, n, o, d, dep, arr, arr_utc, delay, c, dv in rows:
        sched = base + dt.timedelta(minutes=arr_utc)
        actual = None if delay is None else sched + dt.timedelta(minutes=delay)
        con.execute(
            "INSERT INTO flights VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [a, n, o, d, dep, arr, sched, actual, c, dv],
        )
    return con


def test_on_time_means_less_than_15_minutes_late() -> None:
    from flight_pipeline.serve_search import flight_record_rows

    con = _flights_con(
        [
            ("DL", 1, "LIT", "ATL", 360, 480, 600, 14, False, False),  # on time
            ("DL", 1, "LIT", "ATL", 360, 480, 600, 15, False, False),  # late (DOT ArrDel15)
            ("DL", 1, "LIT", "ATL", 360, 480, 600, -5, False, False),  # early: on time
            ("DL", 1, "LIT", "ATL", 360, 480, 600, None, True, False),  # cancelled
            ("DL", 1, "LIT", "ATL", 360, 480, 600, None, False, True),  # diverted
            ("DL", 1, "LIT", "ATL", 360, 480, 600, None, False, False),  # no arrival time
        ]
    )
    [row] = flight_record_rows(con, "flights", 15)
    assert row[4:9] == (6, 2, 1, 1, 1)


def test_usual_times_are_the_most_frequent_minute_across_midnight() -> None:
    """Arrivals at 23:50, 23:50, 23:55, 00:10, 00:15 and 00:20: a median of clock minutes
    gives 12:05, midday; the most frequent minute gives 23:50 (review round 1)."""
    from flight_pipeline.serve_search import flight_record_rows

    arrivals = [1430, 1430, 1435, 10, 15, 20]
    con = _flights_con(
        [("DL", 1, "LIT", "ATL", 1300, m, 0, 0, False, False) for m in arrivals]
        # a tie goes to the earliest minute
        + [
            ("DL", 2, "LIT", "ATL", 600, 700, 0, 0, False, False),
            ("DL", 2, "LIT", "ATL", 500, 650, 0, 0, False, False),
        ]
    )
    rows = {r[1]: r for r in flight_record_rows(con, "flights", 15)}
    assert (rows[1][9], rows[1][10]) == (1300, 1430)
    assert (rows[2][9], rows[2][10]) == (500, 650)


# --- Review round 2: legs chosen from every leg of both numbers -------------------------


def test_the_meeting_leg_is_found_when_it_is_not_the_most_flown() -> None:
    from flight_pipeline.fallbacks import not_covered_from_legs

    first = [_rec("DL410", "DCA", "ATL", 360, 465)]
    # DL801 flies BWI-ATL on more days than ATL-BWI; the ATL-BWI leg meets DL410.
    second = [
        flight_record(
            "DL801",
            "BWI",
            "ATL",
            300,
            420,
            scheduled=365,
            on_time=300,
            cancelled=0,
            diverted=0,
            excluded=0,
        ),
        flight_record(
            "DL801",
            "ATL",
            "BWI",
            550,
            660,
            scheduled=364,
            on_time=300,
            cancelled=0,
            diverted=0,
            excluded=0,
        ),
    ]
    nc, swapped = not_covered_from_legs(first, second, HUBS, _pool)
    assert not swapped
    assert nc.reason == "not_sold_or_rare"
    assert (nc.second.origin, nc.second.dest, nc.layover_min) == ("ATL", "BWI", 85)


def test_reverse_order_is_used_only_when_the_asked_order_never_meets() -> None:
    from flight_pipeline.fallbacks import not_covered_from_legs

    a = [_rec("DL1", "LIT", "ATL", 360, 480)]
    b = [_rec("DL2", "ATL", "LGA", 560, 700)]
    nc, swapped = not_covered_from_legs(b, a, HUBS, _pool)
    assert swapped
    assert nc.first.flight_number == "DL1"
    nc2, swapped2 = not_covered_from_legs(a, b, HUBS, _pool)
    assert not swapped2
    assert nc2.first.flight_number == "DL1"


def test_the_most_informative_meeting_reason_wins() -> None:
    from flight_pipeline.fallbacks import not_covered_from_legs

    first = [_rec("DL1", "LIT", "ATL", 360, 480)]
    second = [
        _rec("DL2", "ATL", "LIT", 560, 650),  # back to the origin
        flight_record(
            "DL2",
            "ATL",
            "LGA",
            600,
            750,
            scheduled=10,
            on_time=9,
            cancelled=0,
            diverted=0,
            excluded=0,
        ),  # fewer days, but a real one-stop trip
    ]
    nc, _ = not_covered_from_legs(first, second, HUBS, _pool)
    assert nc.reason == "not_sold_or_rare"
    assert nc.second.dest == "LGA"


def test_no_legs_meet_in_either_order_uses_the_usual_legs() -> None:
    from flight_pipeline.fallbacks import not_covered_from_legs

    nc, swapped = not_covered_from_legs(
        [_rec("DL1", "LIT", "ATL", 360, 480)], [_rec("DL2", "SEA", "LGA", 560, 900)], HUBS, _pool
    )
    assert (nc.reason, swapped) == ("no_meeting_airport", False)


def test_a_hub_minimum_applies_as_the_builder_applies_it() -> None:
    from flight_pipeline.fallbacks import minimum_connection

    params = PARAMETERS.model_copy(update={"min_connection_by_hub": {"ATL": 40}})
    assert minimum_connection("ATL", False, params) == 40
    assert minimum_connection("ATL", True, params) == 45
    assert minimum_connection("DFW", False, params) == 30
    nc = not_covered(
        _rec("DL1", "LIT", "ATL", 360, 480),
        _rec("DL2", "ATL", "LGA", 515, 700),
        HUBS,
        _pool,
        params,
    )
    assert nc.reason == "layover_outside_limits"
    assert nc.min_connection_min == 40


# --- Review round 3 -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("arrives", "departs", "reason", "layover", "early"),
    [
        (834, 625, "leaves_before_arrival", None, 209),  # 13:54, then 10:25
        (600, 599, "leaves_before_arrival", None, 1),
        (480, 1080, "layover_outside_limits", 600, None),  # a 10-hour daytime wait
        (1260, 420, "layover_outside_limits", 600, None),  # 21:00 to 07:00: overnight
        (1430, 10, "layover_outside_limits", 20, None),  # 20 minutes across midnight
        (1400, 20, "not_sold_or_rare", 60, None),  # an hour across midnight connects
    ],
)
def test_a_flight_that_leaves_first_is_not_a_long_layover(
    arrives: int, departs: int, reason: str, layover: int | None, early: int | None
) -> None:
    nc = not_covered(
        _rec("DL1", "LIT", "ATL", 300, arrives),
        _rec("DL2", "ATL", "LGA", departs, 900),
        HUBS,
        _pool,
    )
    assert (nc.reason, nc.layover_min, nc.leaves_early_min) == (reason, layover, early)


def test_a_configured_minimum_sample_decides_rates_and_small_samples() -> None:
    params = PARAMETERS.model_copy(update={"min_sample_days": 40})
    leg = flight_record(
        "DL1",
        "LIT",
        "ATL",
        300,
        400,
        scheduled=35,
        on_time=30,
        cancelled=0,
        diverted=0,
        excluded=0,
        params=params,
    )
    assert leg.status == "insufficient_data"
    assert leg.small_sample is not None


# --- Review round 4 -----------------------------------------------------------------------


def _schedules(*schedules: tuple[int, int, int]):  # type: ignore[no-untyped-def]
    """DL1 MSP-GTF flown ``count`` times at each (departure, arrival, count)."""
    return _flights_con(
        [
            ("DL", 1, "MSP", "GTF", dep, arr, 0, 0, False, False)
            for dep, arr, count in schedules
            for _ in range(count)
        ]
    )


def test_usual_times_are_one_schedule_never_two_mixed() -> None:
    """DL3847's case: 21:35 is the most frequent departure and 20:32 the most frequent
    arrival, but of different schedules. Together they would land before taking off."""
    from flight_pipeline.serve_search import flight_record_rows

    con = _schedules((1135, 1232, 4), (1295, 1397, 3), (1295, 1398, 3), (1100, 1232, 1))
    [row] = flight_record_rows(con, "flights", 15)
    assert (row[9], row[10]) == (1135, 1232)
    [tied] = flight_record_rows(_schedules((700, 800, 2), (600, 900, 2)), "flights", 15)
    assert (tied[9], tied[10]) == (600, 900)  # ties to the earliest departure


def test_the_recount_rejects_times_that_were_never_one_schedule(tmp_path: Path) -> None:
    import duckdb

    from flight_pipeline.serve_search import flight_record_rows, record_recount_problems

    source = _schedules((1135, 1232, 4), (1295, 1397, 3))
    [row] = flight_record_rows(source, "flights", 15)
    db = tmp_path / "records.duckdb"
    con = duckdb.connect(str(db))
    con.execute(
        "CREATE TABLE flight_records (airline VARCHAR, number INTEGER, origin VARCHAR, "
        "dest VARCHAR, scheduled_days INTEGER, on_time INTEGER, cancelled INTEGER, "
        "diverted INTEGER, excluded INTEGER, dep_local_min INTEGER, arr_local_min INTEGER)"
    )
    con.execute("INSERT INTO flight_records VALUES (?,?,?,?,?,?,?,?,?,?,?)", list(row))
    con.close()
    assert record_recount_problems(db, source) == []
    for dep, arr in ((1295, 1232), (1295, 1397)):  # mixed; real but not the most frequent
        con = duckdb.connect(str(db))
        con.execute("UPDATE flight_records SET dep_local_min = ?, arr_local_min = ?", [dep, arr])
        con.close()
        assert any("usual times" in x for x in record_recount_problems(db, source))


# --- Review round 5 -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("first_departs", "arrives", "departs", "reason"),
    [
        (300, 440, 1185, "layover_outside_limits"),  # 07:20, then 19:45 the same day
        (1380, 30, 1430, "leaves_before_arrival"),  # lands 00:30 after the 23:50 left
        # review round 6: UA5723 lands 2 minutes "before" it leaves, a time zone west
        (365, 363, 1220, "layover_outside_limits"),
    ],
)
def test_a_later_departure_the_same_day_is_a_long_wait(
    first_departs: int, arrives: int, departs: int, reason: str
) -> None:
    nc = not_covered(
        _rec("AA1", "LIT", "ATL", first_departs, arrives),
        _rec("AA2", "ATL", "LGA", departs, 1400),
        HUBS,
        _pool,
    )
    assert nc.reason == reason
    assert (nc.layover_min, nc.leaves_early_min) == {
        440: (745, None),
        30: (None, 40),
        363: (857, None),
    }[arrives]

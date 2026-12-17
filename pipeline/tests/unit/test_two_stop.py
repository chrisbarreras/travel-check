"""Trips with two stops (specs/010-multi-stop FR-001 to FR-007, research R2-R4).

The main trip flies LIT-ATL-DTW-ANC every day of a 40-day period, with the days below set by
hand. Times are UTC; the minimum connection is 30 minutes and boarding closes 15 before, so a
connection works from 45 minutes of actual time.

| Day | What happens | Counted as |
|---|---|---|
| 0 | flight 1 arrives 45 min late: 15 min at ATL | failed at ATL |
| 1 | flight 2 arrives 60 min late: 30 min at DTW | failed at DTW |
| 2 | flight 2 cancelled | failed at ATL (both connections fail) |
| 3 | flight 3 cancelled | failed at DTW |
| 4 | flight 1 late as on day 0, and flight 3 cancelled | failed at ATL only |
| 5 | flight 3 diverted | failed at DTW |
| 6 | flight 2's times are missing | left out (quality) |
| 7 | flight 3 not scheduled | not connecting |
| 8-39 | on time | worked |
"""

from __future__ import annotations

import datetime as dt
import zipfile
from pathlib import Path
from typing import Any

import duckdb
import pytest
from pydantic import ValidationError

from flight_pipeline.api_models import DataVersion, TwoStopParameters, TwoStopTrip
from flight_pipeline.config import Config, Period, load_config
from flight_pipeline.prepare.db1b import load_sold_two_stop
from flight_pipeline.serve import ServeMeta, content_digest
from flight_pipeline.serve_search import mask_offsets
from flight_pipeline.serve_stage import add_two_stop
from flight_pipeline.showcase.models import AirportInfo, Assumptions, DataPeriod
from flight_pipeline.slots import build_slots
from flight_pipeline.two_stop import (
    TripRow,
    add_to_database,
    build_trips,
    recount_problems,
    table_problems,
)
from tests.unit.test_itineraries import rules

START = dt.date(2025, 3, 1)
DAYS = 40
PERIOD = DataPeriod(start=START, end=START + dt.timedelta(days=DAYS - 1), db1b_quarters=["2025-1"])
PARAMS = TwoStopParameters(
    min_sold_passengers=10,
    recurrence_threshold=0.6,
    min_sample_days=30,
    month_min_days=20,
    boarding_cutoff_min=15,
)
COLUMNS = (
    "marketing_airline VARCHAR, flight_number INTEGER, service_date DATE, origin VARCHAR, "
    "dest VARCHAR, sched_dep_utc TIMESTAMP, sched_arr_utc TIMESTAMP, sched_dep_local_min INTEGER, "
    "sched_arr_local_min INTEGER, actual_dep_utc TIMESTAMP, actual_arr_utc TIMESTAMP, "
    "cancelled BOOLEAN, diverted BOOLEAN, quality_flag VARCHAR"
)


def flight(
    day: int,
    number: int,
    origin: str,
    dest: str,
    dep: int,
    arr: int,
    *,
    airline: str = "DL",
    late_dep: int = 0,
    late_arr: int = 0,
    dep_local: int | None = None,
    arr_local: int | None = None,
    cancelled: bool = False,
    diverted: bool = False,
    quality: str = "ok",
) -> tuple[Any, ...]:
    """Minutes after midnight; ``arr`` may pass 1440. Clocks show UTC unless given."""
    midnight = dt.datetime.combine(START + dt.timedelta(days=day), dt.time())

    def at(minute: int) -> dt.datetime:
        return midnight + dt.timedelta(minutes=minute)

    gone = cancelled or quality != "ok"
    return (
        airline,
        number,
        midnight.date(),
        origin,
        dest,
        at(dep),
        at(arr),
        dep % 1440 if dep_local is None else dep_local,
        arr % 1440 if arr_local is None else arr_local,
        None if gone else at(dep + late_dep),
        None if gone or diverted else at(arr + late_arr),
        cancelled,
        diverted,
        quality,
    )


def main_trip() -> list[tuple[Any, ...]]:
    rows: list[tuple[Any, ...]] = []
    for d in range(DAYS):
        rows.append(flight(d, 1, "LIT", "ATL", 480, 600, late_arr=45 if d in (0, 4) else 0))
        rows.append(
            flight(
                d,
                2,
                "ATL",
                "DTW",
                660,
                780,
                late_arr=60 if d == 1 else 0,
                cancelled=d == 2,
                quality="missing_actual_times" if d == 6 else "ok",
            )
        )
        if d != 7:
            rows.append(
                flight(d, 3, "DTW", "ANC", 870, 1200, cancelled=d in (3, 4), diverted=d == 5)
            )
    return rows


SOLD = [("LIT", "ATL", "DTW", "ANC", "DL", "DL", "DL", 10)]


def trips(
    flights: list[tuple[Any, ...]], sold: list[tuple[Any, ...]] | None = None, **overrides: Any
) -> list[TripRow]:
    return trips_in(duckdb.connect(), flights, sold, **overrides)


def trips_in(
    con: duckdb.DuckDBPyConnection,
    flights: list[tuple[Any, ...]],
    sold: list[tuple[Any, ...]] | None = None,
    **overrides: Any,
) -> list[TripRow]:
    con.execute(f"CREATE TABLE flights ({COLUMNS})")
    con.executemany(f"INSERT INTO flights VALUES ({', '.join('?' * 14)})", flights)
    con.execute(
        "CREATE TABLE sold (origin VARCHAR, stop1 VARCHAR, stop2 VARCHAR, dest VARCHAR, "
        "airline1 VARCHAR, airline2 VARCHAR, airline3 VARCHAR, passengers INTEGER)"
    )
    con.executemany("INSERT INTO sold VALUES (?, ?, ?, ?, ?, ?, ?, ?)", sold or SOLD)
    build_slots(con, "flights", (PERIOD.start, PERIOD.end), 30, "slots")
    return build_trips(
        con,
        flights="flights",
        slots="slots",
        sold="sold",
        rules=rules(**overrides),
        params=PARAMS,
        period=PERIOD,
    )


def test_counts_match_the_hand_checked_days() -> None:
    [row] = trips(main_trip())
    t = row.trip
    assert t.itinerary_id == "LIT-ATL-DTW-ANC:DL0800+DL1100+DL1430"
    assert (t.paired_days, t.count_worked, t.excluded_quality) == (38, 32, 1)
    assert t.rate == pytest.approx(32 / 38, abs=1e-6)
    first, second = t.connections
    assert (first.failed_here, second.failed_here) == (3, 3)
    # Each connection alone: ATL fails on days 0, 2 and 4; DTW on days 1 to 5.
    assert (first.count_feasible, second.count_feasible) == (35, 33)
    assert (t.cancelled_days, t.diverted_days) == (3, 1)
    assert mask_offsets(row.paired_mask) == [d for d in range(DAYS) if d not in (6, 7)]
    # Day 6 has no actual times; on day 7 the flights do not connect, which is neither kind.
    assert (mask_offsets(row.excluded_mask), mask_offsets(row.open_mask)) == ([6], [])
    # March has 31 days, two of them left out; April's 9 days are too few for a rate.
    assert [(m.month, m.paired_days, m.count_worked) for m in t.months] == [
        ("2025-03", 29, 23),
        ("2025-04", 9, 9),
    ]
    assert t.months[0].rate == pytest.approx(23 / 29, abs=1e-6)
    assert t.months[1].rate is None


def test_the_rate_is_not_the_product_of_the_connections() -> None:
    [row] = trips(main_trip())
    first, second = row.trip.connections
    assert first.rate is not None
    assert second.rate is not None
    assert row.trip.rate is not None
    assert abs(first.rate * second.rate - row.trip.rate) > 0.01


def test_usual_schedule_and_numbers() -> None:
    [row] = trips(main_trip())
    t = row.trip
    assert [(leg.flight_number, leg.dep_local_min, leg.arr_local_min) for leg in t.legs] == [
        ("DL1", 480, 600),
        ("DL2", 660, 780),
        ("DL3", 870, 1200),
    ]
    assert [c.layover_min for c in t.connections] == [60, 90]
    assert t.travel_min == 720
    assert row.day_offsets == (0, 0)
    assert t.arr_day_offset == 0


def test_a_stop_overnight_matches_the_next_day_and_leaves_out_the_last_day() -> None:
    rows: list[tuple[Any, ...]] = []
    for d in range(DAYS):
        rows.append(flight(d, 1, "LIT", "ATL", 1200, 1320))
        rows.append(flight(d, 2, "ATL", "DTW", 1380, 1470))  # lands at 00:30
        rows.append(flight(d, 3, "DTW", "ANC", 120, 400))  # 02:00 the next day
    [row] = trips(rows)
    assert row.day_offsets == (0, 1)
    assert row.trip.arr_day_offset == 1
    assert row.trip.connections[1].layover_min == 90
    # The last day's third flight is after the period: left out, not a failure.
    assert (row.trip.paired_days, row.trip.count_worked) == (DAYS - 1, DAYS - 1)
    assert (mask_offsets(row.excluded_mask), mask_offsets(row.open_mask)) == ([], [DAYS - 1])


def test_a_trip_across_the_date_line_is_not_known_on_the_first_day() -> None:
    """From Guam (UTC+10) at 6:00, to Honolulu (UTC-10) at 18:00 the day before. The second
    flight is dated the day before the first, so on the first day it is not in the data."""
    rows: list[tuple[Any, ...]] = []
    for d in range(DAYS):
        rows.append(flight(d, 1, "GUM", "HNL", -240, 240, dep_local=360, arr_local=1080))
        rows.append(flight(d, 2, "HNL", "SFO", 1800, 2100, dep_local=1200, arr_local=240))
        rows.append(flight(d, 3, "SFO", "ANC", 750, 1030, dep_local=330, arr_local=550))
    [row] = trips(rows, sold=[("GUM", "HNL", "SFO", "ANC", "DL", "DL", "DL", 12)])
    assert row.day_offsets == (-1, 0)
    assert (row.trip.travel_min, row.trip.arr_day_offset) == (1270, 0)
    assert (row.trip.paired_days, row.trip.count_worked) == (DAYS - 1, DAYS - 1)
    assert mask_offsets(row.paired_mask) == list(range(1, DAYS))
    assert (mask_offsets(row.excluded_mask), mask_offsets(row.open_mask)) == ([], [0])


def test_the_recurrence_rule_applies_to_the_whole_trip() -> None:
    """Each connection connects on 60% of days or more, both together on half."""

    def rows(third_days: range) -> list[tuple[Any, ...]]:
        out: list[tuple[Any, ...]] = []
        for d in range(DAYS):
            if d < 30:
                out.append(flight(d, 1, "LIT", "ATL", 480, 600))
            out.append(flight(d, 2, "ATL", "DTW", 660, 780))
            if d in third_days:
                out.append(flight(d, 3, "DTW", "ANC", 870, 1200))
        return out

    assert trips(rows(range(10, DAYS))) == []  # 20 of 40 days
    [row] = trips(rows(range(6, DAYS)))  # 24 of 40 days: exactly 60%
    assert row.trip.paired_days == 24
    assert (row.trip.status, row.trip.rate) == ("insufficient_data", None)
    assert all(c.rate is None for c in row.trip.connections)


@pytest.mark.parametrize(
    ("sold", "count"),
    [
        (("LIT", "ATL", "DTW", "ANC", "DL", "DL", "DL", 9), 0),  # below the minimum
        (("LIT", "ATL", "DTW", "ANC", "DL", "DL", "UA", 50), 0),  # sold with another airline
        (("LIT", "ATL", "DTW", "ATL", "DL", "DL", "DL", 50), 0),  # an airport twice
        (("LIT", "ATL", "DTW", "ANC", "DL", "DL", "DL", 10), 1),
    ],
)
def test_only_sold_routings(sold: tuple[Any, ...], count: int) -> None:
    flights = main_trip() + [flight(d, 9, "DTW", "ATL", 870, 990) for d in range(DAYS)]
    assert len(trips(flights, [sold])) == count


def test_partner_airlines_need_the_partner_minimum() -> None:
    def rows(wait: int) -> list[tuple[Any, ...]]:
        out: list[tuple[Any, ...]] = []
        for d in range(DAYS):
            out.append(flight(d, 1, "LIT", "ORD", 480, 600, airline="AA"))
            out.append(flight(d, 2, "ORD", "SEA", 660, 900, airline="AA"))
            out.append(flight(d, 3, "SEA", "ANC", 900 + wait, 1200, airline="AS"))
        return out

    sold = [("LIT", "ORD", "SEA", "ANC", "AA", "AA", "AS", 40)]
    assert trips(rows(40), sold) == []
    [row] = trips(rows(45), sold)
    assert [c.min_connection_min for c in row.trip.connections] == [30, 45]
    # Two airlines that are not partners never form a trip.
    other = [tuple("UA" if x == "AS" else x for x in r) for r in rows(60)]
    assert trips(other, [("LIT", "ORD", "SEA", "ANC", "AA", "AA", "UA", 40)]) == []


def test_layover_limits_apply_at_each_stop() -> None:
    rows = [flight(d, 1, "LIT", "ATL", 480, 600) for d in range(DAYS)]
    rows += [flight(d, 2, "ATL", "DTW", 660, 780) for d in range(DAYS)]
    rows += [flight(d, 3, "DTW", "ANC", 780 + 241, 1200) for d in range(DAYS)]
    assert trips(rows) == []


def test_the_model_refuses_counts_that_do_not_add_up() -> None:
    [row] = trips(main_trip())
    data = row.trip.model_dump()
    for change in (
        {"count_worked": 33},
        {"paired_days": 39},
        {"rate": 0.5},
        {"cancelled_days": 7},
        {"route_id": "LIT-DTW"},
        {"months": data["months"][:1]},
    ):
        with pytest.raises(ValidationError):
            TwoStopTrip.model_validate({**data, **change})


def test_sold_routings_from_the_ticket_sample(tmp_path: Path) -> None:
    header = "MktCoupons,Year,Quarter,AirportGroup,TkCarrierGroup,Passengers\n"
    one = tmp_path / "1.csv"
    two = tmp_path / "2.csv"
    one.write_text(
        header
        + "3.00,2024,3,LIT:ATL:DTW:ANC,DL:DL:DL,6.00\n"
        + "3.00,2024,3,LIT:ATL:DTW:ANC,DL:--:DL,50.00\n"  # a selling airline not recorded
        + "3.00,2024,3,LIT:ATL:DTW:FAI,DL:DL:DL,9.00\n"  # below the minimum
        + "2.00,2024,3,LIT:ATL:ANC,DL:DL,99.00\n",
        encoding="utf-8",
    )
    two.write_text(header + "3.00,2024,4,LIT:ATL:DTW:ANC,DL:DL:D1,4.00\n", encoding="utf-8")
    con = duckdb.connect()
    load_sold_two_stop(con, [one, two], {"D1": "DL"}, 10, "sold")
    assert con.execute("SELECT * FROM sold").fetchall() == [
        ("LIT", "ATL", "DTW", "ANC", "DL", "DL", "DL", 10)
    ]


# --- In the API database --------------------------------------------------------------------


def database(tmp_path: Path, period: DataPeriod = PERIOD) -> tuple[Path, duckdb.DuckDBPyConnection]:
    """A database with only what the two-stop step needs, and the trip above added to it."""
    path = tmp_path / "api.duckdb"
    meta = ServeMeta(
        schema_version="1.3.0",
        data_version=DataVersion(
            code_version="1", git_commit="a" * 40, config_sha256="b" * 64, notes_sha256="c" * 64
        ),
        built_at="2026-12-16T00:00:00+00:00",
        period=period,
        assumptions=Assumptions(
            min_connection_default_min=30,
            min_connection_partner_min=45,
            boarding_cutoff_min=15,
            recurrence_threshold=0.6,
            min_sample_days=30,
            monthly_min_sample=20,
            buffer_share=0.95,
            faster_margin=0.02,
            faster_min_saving_min=15,
        ),
        measurements={},
    )
    con = duckdb.connect(str(path))
    con.execute("CREATE TABLE meta (schema_version VARCHAR, document VARCHAR)")
    con.execute("CREATE TABLE routes (route_id VARCHAR, document_sha256 VARCHAR)")
    con.execute(
        "CREATE TABLE other_days (itinerary_id VARCHAR, not_counted INTEGER[], outside INTEGER[])"
    )
    con.execute("INSERT INTO meta VALUES ('1.3.0', ?)", [meta.model_dump_json()])
    con.execute(
        "CREATE TABLE airports (code VARCHAR PRIMARY KEY, name VARCHAR, city VARCHAR, "
        "lat DOUBLE, lon DOUBLE)"
    )
    con.close()
    source = duckdb.connect()
    airports = [
        AirportInfo(code=c, name=c, city=c, lat=40.0, lon=-90.0)
        for c in ("LIT", "ATL", "DTW", "ANC")
    ]
    add_to_database(path, source, trips_in(source, main_trip()), PARAMS, airports)
    return path, source


def problems(path: Path) -> list[str]:
    con = duckdb.connect(str(path), read_only=True)
    try:
        [(document,)] = con.execute("SELECT document FROM meta").fetchall()
        return table_problems(con, ServeMeta.model_validate_json(document))
    finally:
        con.close()


def test_the_stored_trips_are_valid_and_match_a_recount(tmp_path: Path) -> None:
    path, source = database(tmp_path)
    assert problems(path) == []
    assert recount_problems(path, source, max_layover=240) == []
    before = content_digest(path)
    airports = [AirportInfo(code="LIT", name="Other", city="Other", lat=0.0, lon=0.0)]
    again = trips_in(duckdb.connect(), main_trip())
    add_to_database(path, source, again, PARAMS, airports)
    assert content_digest(path) == before  # repeatable; a known airport keeps its name


def test_a_changed_sold_minimum_takes_effect_without_deleting_files(tmp_path: Path) -> None:
    """specs/011 FR-008: the file of sold routings is written once and holds them all; the
    configured minimum applies when the trips are built."""
    raw = tmp_path / "raw" / "db1b"
    raw.mkdir(parents=True)
    with zipfile.ZipFile(raw / "2025-1.zip", "w") as z:
        z.writestr(
            "market.csv",
            "MktCoupons,Year,Quarter,AirportGroup,TkCarrierGroup,Passengers\n"
            "3.00,2025,1,LIT:ATL:DTW:ANC,DL:DL:DL,7.00\n",
        )
    base = load_config(Path(__file__).parents[3] / "config" / "phase1.toml")

    def configured(minimum: int) -> Config:
        return base.model_copy(
            update={
                "paths": base.paths.model_copy(
                    update={
                        "raw_dir": str(tmp_path / "raw"),
                        "derived_dir": str(tmp_path / "derived"),
                    }
                ),
                "period": Period(start="2025-03", end="2026-02"),
                "sources": base.sources.model_copy(
                    update={"db1b": base.sources.db1b.model_copy(update={"quarters": ["2025-1"]})}
                ),
                "two_stop": base.two_stop.model_copy(update={"min_sold_passengers": minimum}),
            }
        )

    year = PERIOD.model_copy(update={"end": dt.date(2026, 2, 28)})
    path, _ = database(tmp_path, year)
    con = duckdb.connect()
    con.execute(f"CREATE TABLE flights ({COLUMNS})")
    con.executemany(
        f"INSERT INTO flights VALUES ({', '.join('?' * 14)})",
        [
            row
            for d in range(365)
            for row in (
                flight(d, 1, "LIT", "ATL", 480, 600),
                flight(d, 2, "ATL", "DTW", 660, 780),
                flight(d, 3, "DTW", "ANC", 870, 1290),
            )
        ],
    )
    build_slots(con, "flights", (year.start, year.end), 30, "slots")

    def built(minimum: int) -> list[str]:
        add_two_stop(con, configured(minimum), path, None)
        with duckdb.connect(str(path), read_only=True) as db:
            return [
                str(i) for (i,) in db.execute("SELECT itinerary_id FROM two_stop_trips").fetchall()
            ]

    assert built(10) == []
    written = (tmp_path / "derived" / "sold_two_stop.parquet").read_bytes()
    assert built(7) == ["LIT-ATL-DTW-ANC:DL0800+DL1100+DL1430"]
    assert (tmp_path / "derived" / "sold_two_stop.parquet").read_bytes() == written


def test_the_recount_finds_a_wrong_count(tmp_path: Path) -> None:
    path, source = database(tmp_path)
    source.execute(
        "UPDATE flights SET cancelled = true WHERE flight_number = 1 AND service_date = ?",
        [START + dt.timedelta(days=20)],
    )
    [problem] = recount_problems(path, source, max_layover=240)
    assert "stored [38, 32, 3, 3], recounted [38, 31, 4, 3]" in problem


@pytest.mark.parametrize(
    ("sql", "message"),
    [
        ("UPDATE two_stop_trips SET rate = 0.9", "columns differ"),
        (
            "UPDATE two_stop_trips SET paired_mask = '\\x01\\x00\\x00\\x00\\x00'::BLOB",
            "paired_mask",
        ),
        ("UPDATE two_stop_trips SET excluded_mask = paired_mask", "excluded_mask"),
        ("UPDATE two_stop_trips SET document = '{}'", "invalid document"),
        ("DELETE FROM two_stop_slots WHERE number = 2", "exactly the trips' slots"),
        ("DELETE FROM airports WHERE code = 'DTW'", "airports missing"),
        ("DROP TABLE two_stop_slots", "tables missing"),
    ],
)
def test_tampered_tables_are_reported(tmp_path: Path, sql: str, message: str) -> None:
    path, _ = database(tmp_path)
    con = duckdb.connect(str(path))
    con.execute(sql)
    con.close()
    assert any(message in p for p in problems(path))

"""Two-stop trips in the test database (specs/010-multi-stop), built with the pipeline's own
code from synthetic flights. Every flight is daily for the whole period; clock times are UTC.

| Numbers | Trip | Days |
|---|---|---|
| DL8201, DL8202, DL8203 | LIT-ATL-SEA-ANC, on a pair without one-stop routes | ``main_flights`` |
| DL8211, DL8212, DL8213 | LIT-ATL-BOS-LGA, on a pair with one-stop routes | always works |
| DL8221, DL8222, DL8223 | LIT-ORD-BOS-LGA, on the same pair | flight 2 cancelled every 5th day |
| DL8231, DL8232, DL8233 | LAS-PHX-SAT-MCO | actual times recorded on 25 days only |
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import duckdb
from flight_pipeline.config import load_config
from flight_pipeline.serve_search import insert_rows
from flight_pipeline.showcase.models import AirportInfo, DataPeriod
from flight_pipeline.slots import build_slots
from flight_pipeline.two_stop import add_to_database, build_trips, parameters_for

REPO = Path(__file__).resolve().parents[3]
# DL8202 flew as DL8292 on these days.
RENAMED = range(10, 20)
THIN_DAYS = 25
SOLD = [
    ("LIT", "ATL", "SEA", "ANC", "DL", "DL", "DL", 12),
    ("LIT", "ATL", "BOS", "LGA", "DL", "DL", "DL", 25),
    ("LIT", "ORD", "BOS", "LGA", "DL", "DL", "DL", 10),
    ("LAS", "PHX", "SAT", "MCO", "DL", "DL", "DL", 10),
]
AIRPORTS = [
    AirportInfo(code="ANC", name="Ted Stevens Anchorage", city="Anchorage, AK", lat=61.2, lon=-150),
    AirportInfo(code="SEA", name="Seattle/Tacoma", city="Seattle, WA", lat=47.4, lon=-122.3),
]
COLUMNS = (
    "marketing_airline VARCHAR, flight_number INTEGER, service_date DATE, origin VARCHAR, "
    "dest VARCHAR, sched_dep_local_min INTEGER, sched_arr_local_min INTEGER, "
    "sched_dep_utc TIMESTAMP, sched_arr_utc TIMESTAMP, actual_dep_utc TIMESTAMP, "
    "actual_arr_utc TIMESTAMP, cancelled BOOLEAN, diverted BOOLEAN, quality_flag VARCHAR"
)


def _flight(
    date: dt.date, number: int, leg: str, dep: int, arr: int, state: str = "ok", late: int = 0
) -> tuple[Any, ...]:
    """``state``: ok, cancelled, diverted or missing (no actual times)."""
    origin, dest = leg.split("-")
    midnight = dt.datetime.combine(date, dt.time())
    sched_dep, sched_arr = (midnight + dt.timedelta(minutes=m) for m in (dep, arr))
    return (
        "DL",
        number,
        date,
        origin,
        dest,
        dep,
        arr,
        sched_dep,
        sched_arr,
        sched_dep if state in ("ok", "diverted") else None,
        sched_arr + dt.timedelta(minutes=late) if state == "ok" else None,
        state == "cancelled",
        state == "diverted",
        "missing_actual_times" if state == "missing" else "ok",
    )


def main_flights(date: dt.date, k: int) -> list[tuple[Any, ...]]:
    """Day 0: flight 1 is 45 minutes late (fails at ATL). Day 1: flight 2 is 60 late (fails at
    SEA). Day 2: flight 2 cancelled (ATL). Day 3: flight 3 cancelled (SEA). Day 4: as on days 0
    and 3 together (ATL only). Day 5: flight 3 diverted (SEA). Day 6: no actual times for
    flight 2 (left out). Day 7: no flight 3 (not connecting). So of the period's 365 days 363
    are paired, and 3 fail at each stop."""
    out = [
        _flight(date, 8201, "LIT-ATL", 480, 600, late=45 if k in (0, 4) else 0),
        _flight(
            date,
            8292 if k in RENAMED else 8202,
            "ATL-SEA",
            660,
            780,
            {2: "cancelled", 6: "missing"}.get(k, "ok"),
            60 if k == 1 else 0,
        ),
    ]
    if k != 7:
        state = {3: "cancelled", 4: "cancelled", 5: "diverted"}.get(k, "ok")
        out.append(_flight(date, 8203, "SEA-ANC", 870, 1200, state))
    return out


def flights(period: DataPeriod) -> list[tuple[Any, ...]]:
    out: list[tuple[Any, ...]] = []
    for k in range((period.end - period.start).days + 1):
        date = period.start + dt.timedelta(days=k)
        out += main_flights(date, k)
        out += [
            _flight(date, 8211, "LIT-ATL", 780, 900),
            _flight(date, 8212, "ATL-BOS", 960, 1080),
            _flight(date, 8213, "BOS-LGA", 1140, 1200),
            _flight(date, 8221, "LIT-ORD", 360, 480),
            _flight(date, 8222, "ORD-BOS", 540, 660, "cancelled" if k % 5 == 0 else "ok"),
            _flight(date, 8223, "BOS-LGA", 720, 780),
            # The third flight leaves after midnight, so the last day's trip ends after the data.
            _flight(date, 8231, "LAS-PHX", 1080, 1140, "ok" if k < THIN_DAYS else "missing"),
            _flight(date, 8232, "PHX-SAT", 1200, 1320),
            _flight(date, 8233, "SAT-MCO", 30, 150),
        ]
    return out


def add_flights(con: duckdb.DuckDBPyConnection, period: DataPeriod) -> None:
    """The flights in the fixture's search source, for their numbers and their own records."""
    con.execute(f"CREATE OR REPLACE TEMP TABLE _two ({COLUMNS})")
    insert_rows(con, "_two", flights(period))
    con.execute(
        "INSERT INTO flights BY NAME "
        "SELECT * EXCLUDE (sched_dep_utc, actual_dep_utc, quality_flag) FROM _two"
    )
    con.execute(
        "INSERT INTO slots_days SELECT 'TWO-STOP', service_date, marketing_airline, "
        "flight_number FROM _two"
    )
    con.execute("DROP TABLE _two")


def add_trips(database: Path, period: DataPeriod) -> None:
    """The two-stop tables, as ``serve-search`` adds them."""
    cfg = load_config(REPO / "config" / "phase1.toml")
    con = duckdb.connect()
    con.execute(f"CREATE TABLE flights ({COLUMNS})")
    insert_rows(con, "flights", flights(period))
    con.execute(
        "CREATE TABLE sold (origin VARCHAR, stop1 VARCHAR, stop2 VARCHAR, dest VARCHAR, "
        "airline1 VARCHAR, airline2 VARCHAR, airline3 VARCHAR, passengers INTEGER)"
    )
    insert_rows(con, "sold", list(SOLD))
    build_slots(con, "flights", (period.start, period.end), 30, "slots")
    params = parameters_for(cfg.itineraries, cfg.feasibility)
    trips = build_trips(
        con,
        flights="flights",
        slots="slots",
        sold="sold",
        rules=cfg.itineraries,
        params=params,
        period=period,
    )
    add_to_database(database, con, trips, params, AIRPORTS)
    con.close()

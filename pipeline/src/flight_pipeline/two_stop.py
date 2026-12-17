"""Trips with two stops (specs/010-multi-stop research R1-R4, data-model.md).

A trip is three schedule slots through two connecting airports. Its two connections run
through the one-stop matching (``itineraries.match_connections``) and the one-stop outcomes
(``feasibility``) unchanged; this module only joins them on the middle flight's day:

1. **Candidates**: slots of a sold routing (three flights, with the selling airlines), each
   scheduled on at least the recurrence threshold share of days, with airlines that may
   connect at both stops.
2. **Days**: the first connection on the first flight's day, and the second on the day of the
   middle flight it connected to. Both must connect; the recurrence threshold applies to the
   whole trip.
3. **Results**: a paired day worked when both connections were feasible. A day that did not
   work is counted once, at the first connection that was not. Rates are never combined.

The parameters are constants here, published in ``meta.two_stop`` (decisions D24, D37).
"""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb

from flight_pipeline.api_models import (
    TwoStopConnection,
    TwoStopLeg,
    TwoStopMonth,
    TwoStopParameters,
    TwoStopTrip,
)
from flight_pipeline.config import Config, Itineraries
from flight_pipeline.feasibility import classify, daily_slack, flight_instances
from flight_pipeline.itineraries import match_connections
from flight_pipeline.serve import ServeMeta
from flight_pipeline.serve_search import day_mask, insert_rows, mask_count, period_days
from flight_pipeline.showcase.models import AirportInfo, DataPeriod

SOLD_FILE = "sold_two_stop.parquet"
TWO_STOP_TABLES = ("two_stop_trips", "two_stop_slots")
_SCALE = 1_000_000
# Days whose trip is partly outside the period: nothing is known about them.
_OUTSIDE = "schedule IN ('start_of_period', 'end_of_period')"


def parameters_for(cfg: Config) -> TwoStopParameters:
    return TwoStopParameters(
        min_sold_passengers=cfg.two_stop.min_sold_passengers,
        recurrence_threshold=cfg.itineraries.recurrence_threshold,
        min_sample_days=cfg.feasibility.min_sample_days,
        month_min_days=cfg.insights.monthly_min_sample,
        boarding_cutoff_min=cfg.feasibility.boarding_cutoff_min,
    )


def _slot_part(slot: str) -> str:
    """The slot's part of an itinerary id, as ``build_itineraries`` writes it."""
    return (
        f"split_part({slot}, '-', 4) || CASE WHEN len(string_split({slot}, '-')) > 4 "
        f"THEN '-' || split_part({slot}, '-', 5) ELSE '' END"
    )


def build_candidates(
    con: duckdb.DuckDBPyConnection,
    slots: str,
    sold: str,
    rules: Itineraries,
    min_sold_passengers: int,
) -> None:
    """``_ts_cand`` (one row per slot triple of a sold routing) and ``_ts_conn`` (the distinct
    connections they use, as ``match_connections`` reads them)."""
    stops = [
        str(a)
        for (a,) in con.execute(
            f"SELECT stop1 FROM {sold} UNION SELECT stop2 FROM {sold} ORDER BY 1"
        ).fetchall()
    ]
    con.execute(
        "CREATE OR REPLACE TEMP TABLE _ts_min (airport VARCHAR, partner BOOLEAN, m INTEGER)"
    )
    insert_rows(
        con,
        "_ts_min",
        [(a, p, rules.min_connection_for(a, partner=p)) for a in stops for p in (False, True)],
    )
    con.execute("CREATE OR REPLACE TEMP TABLE _ts_pair (a VARCHAR, b VARCHAR, partner BOOLEAN)")
    airlines = [
        str(a) for (a,) in con.execute(f"SELECT DISTINCT marketing_airline FROM {slots}").fetchall()
    ]
    listed = {(a, b) for a, b in rules.partners} | {(b, a) for a, b in rules.partners}
    insert_rows(
        con,
        "_ts_pair",
        sorted([(a, a, False) for a in airlines] + [(a, b, True) for a, b in listed if a != b]),
    )
    threshold = round(rules.recurrence_threshold * _SCALE)
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE _ts_cand AS
        WITH s AS (
            SELECT * FROM {slots}
            WHERE CAST(round(recurrence * {_SCALE}) AS BIGINT) >= {threshold}
        )
        SELECT r.origin || '-' || r.stop1 || '-' || r.stop2 || '-' || r.dest || ':'
                   || r.airline1 || {_slot_part("a.slot_id")} || '+'
                   || r.airline2 || {_slot_part("b.slot_id")} || '+'
                   || r.airline3 || {_slot_part("c.slot_id")} AS trip_id,
               r.origin, r.stop1, r.stop2, r.dest, r.airline1, r.airline2, r.airline3,
               r.passengers AS sold_passengers,
               a.slot_id AS slot1, b.slot_id AS slot2, c.slot_id AS slot3,
               m1.m AS min_conn1, m2.m AS min_conn2,
               a.slot_id || '>' || b.slot_id AS conn1, b.slot_id || '>' || c.slot_id AS conn2
        FROM {sold} r
        JOIN _ts_pair p1 ON p1.a = r.airline1 AND p1.b = r.airline2
        JOIN _ts_pair p2 ON p2.a = r.airline2 AND p2.b = r.airline3
        JOIN _ts_min m1 ON m1.airport = r.stop1 AND m1.partner = p1.partner
        JOIN _ts_min m2 ON m2.airport = r.stop2 AND m2.partner = p2.partner
        JOIN s a ON a.origin = r.origin AND a.dest = r.stop1
                AND a.marketing_airline = r.airline1
        JOIN s b ON b.origin = r.stop1 AND b.dest = r.stop2 AND b.marketing_airline = r.airline2
        JOIN s c ON c.origin = r.stop2 AND c.dest = r.dest AND c.marketing_airline = r.airline3
        WHERE r.passengers >= {int(min_sold_passengers)}
          AND r.origin <> r.stop2 AND r.origin <> r.dest AND r.stop1 <> r.dest
        """
    )
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE _ts_conn AS
        SELECT conn1 AS itinerary_id, stop1 AS hub, slot1 AS in_slot, slot2 AS out_slot,
               min_conn1 AS min_conn FROM _ts_cand
        UNION
        SELECT conn2, stop2, slot2, slot3, min_conn2 FROM _ts_cand
        """
    )
    for t in ("_ts_min", "_ts_pair"):
        con.execute(f"DROP TABLE {t}")


def build_days(
    con: duckdb.DuckDBPyConnection,
    *,
    flights: str,
    slots: str,
    rules: Itineraries,
    boarding_cutoff: int,
    period: tuple[dt.date, dt.date],
) -> None:
    """``_ts_days``: one row per trip and day of the first flight (research R2), for trips
    whose two connections can both connect. ``schedule`` is the day's match, and for a paired
    day ``ok1`` and ``ok2`` say whether each connection was feasible."""
    match_connections(
        con,
        "_ts_conn",
        "_ts_match",
        flights=flights,
        slots=slots,
        max_layover=rules.max_layover_min,
        period=period,
    )
    flight_instances(con, flights)
    daily_slack(con, flights, "_ts_match", "_ts_slack", reuse_instances=True)
    classify(con, "_ts_slack", boarding_cutoff, "_ts_outcome")
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE _ts_days AS
        WITH c AS (
            SELECT m.itinerary_id AS conn, m.service_date, m.match_status, m.out_date,
                   o.status, o.outcome, o.any_cancelled, o.any_diverted,
                   m.in_dep, m.in_arr, m.out_dep, m.out_arr
            FROM _ts_match m JOIN _ts_outcome o USING (itinerary_id, service_date)
        ),
        j AS (
            SELECT t.trip_id, c1.service_date, c1.out_date AS date2, c2.out_date AS date3,
                   CASE WHEN c1.match_status <> 'connects' THEN c1.match_status
                        WHEN c2.conn IS NULL AND c1.out_date > DATE '{period[1]}'
                            THEN 'end_of_period'
                        ELSE coalesce(c2.match_status, 'not_connecting') END AS schedule,
                   c1.status = 'paired' AND c2.status = 'paired' AS paired,
                   c1.outcome = 'feasible' AS ok1, c2.outcome = 'feasible' AS ok2,
                   c1.any_cancelled OR c2.any_cancelled AS cancelled,
                   c1.any_diverted OR c2.any_diverted AS diverted,
                   c1.in_dep AS dep1, c1.in_arr AS arr1, c1.out_dep AS dep2, c1.out_arr AS arr2,
                   c2.out_dep AS dep3, c2.out_arr AS arr3
            FROM _ts_cand t
            JOIN c c1 ON c1.conn = t.conn1
            LEFT JOIN c c2 ON c2.conn = t.conn2 AND c2.service_date = c1.out_date
            WHERE t.conn2 IN (SELECT DISTINCT conn FROM c)
        )
        SELECT trip_id, service_date, schedule,
               schedule = 'connects' AND coalesce(paired, false) AS paired,
               coalesce(ok1, false) AS ok1, coalesce(ok2, false) AS ok2,
               coalesce(cancelled, false) AS cancelled, coalesce(diverted, false) AS diverted,
               date2, date3, dep1, arr1, dep2, arr2, dep3, arr3
        FROM j
        """
    )
    # Across the date line a later flight can be dated before the first one (from Guam). On the
    # first days of the period that flight is not in the data, so nothing is known of the trip.
    con.execute(
        f"""
        UPDATE _ts_days SET schedule = 'start_of_period'
        FROM (SELECT trip_id AS t, min(date_diff('day', service_date, least(date2, date3))) AS back
              FROM _ts_days WHERE schedule = 'connects' GROUP BY trip_id HAVING back < 0)
        WHERE trip_id = t AND schedule = 'not_connecting'
          AND date_diff('day', DATE '{period[0]}', service_date) + back < 0
        """
    )
    for t in ("_ts_match", "_ts_slack", "_ts_outcome", "_inst", "_ts_conn"):
        con.execute(f"DROP TABLE IF EXISTS {t}")


@dataclass(frozen=True)
class TripRow:
    """A covered trip with its search keys: the slots, the days after the first flight's date
    on which the second and third usually leave, and three kinds of days of the first flight:
    paired; connecting but left out (a flight's times are missing or inconsistent);
    and those whose trip is partly outside the period, so that nothing is known about them."""

    trip: TwoStopTrip
    slots: tuple[str, str, str]
    day_offsets: tuple[int, int]
    paired_mask: bytes
    excluded_mask: bytes
    open_mask: bytes


def build_trips(
    con: duckdb.DuckDBPyConnection,
    *,
    flights: str,
    slots: str,
    sold: str,
    rules: Itineraries,
    params: TwoStopParameters,
    period: DataPeriod,
) -> list[TripRow]:
    """Every covered two-stop trip, sorted by id."""
    span = (period.start, period.end)
    n_days = period_days(period)
    build_candidates(con, slots, sold, rules, params.min_sold_passengers)
    build_days(
        con,
        flights=flights,
        slots=slots,
        rules=rules,
        boarding_cutoff=params.boarding_cutoff_min,
        period=span,
    )
    threshold = round(params.recurrence_threshold * _SCALE)
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE _ts_ok AS
        SELECT trip_id FROM (
            SELECT trip_id, count(*) FILTER (WHERE schedule = 'connects') AS connect,
                   {n_days} - count(*) FILTER (WHERE {_OUTSIDE}) AS eligible
            FROM _ts_days GROUP BY trip_id
        )
        WHERE connect > 0 AND eligible > 0
          AND CAST(round(round(connect / eligible, 6) * {_SCALE}) AS BIGINT) >= {threshold}
        """
    )
    usual = _usual_schedules(con, flights)
    months = _months(con)
    numbers = {
        str(s): (str(a), str(n[0]["flight_number"]), float(n[0]["share_of_days"]))
        for s, a, n in con.execute(
            f"""SELECT slot_id, marketing_airline, flight_numbers FROM {slots} WHERE slot_id IN (
                SELECT slot1 FROM _ts_cand UNION SELECT slot2 FROM _ts_cand
                UNION SELECT slot3 FROM _ts_cand)"""
        ).fetchall()
    }
    keys = _period_months(period)
    rows = con.execute(
        f"""
        SELECT t.trip_id, t.origin, t.stop1, t.stop2, t.dest, t.sold_passengers,
               t.slot1, t.slot2, t.slot3, t.min_conn1, t.min_conn2,
               count(*) FILTER (WHERE d.paired),
               count(*) FILTER (WHERE d.paired AND d.ok1 AND d.ok2),
               count(*) FILTER (WHERE d.paired AND d.ok1),
               count(*) FILTER (WHERE d.paired AND d.ok2),
               count(*) FILTER (WHERE d.paired AND d.cancelled),
               count(*) FILTER (WHERE d.paired AND d.diverted AND NOT d.cancelled),
               count(*) FILTER (WHERE d.schedule = 'connects' AND NOT d.paired),
               list(date_diff('day', $1::DATE, d.service_date)) FILTER (WHERE d.paired),
               list(date_diff('day', $1::DATE, d.service_date))
                   FILTER (WHERE d.schedule = 'connects' AND NOT d.paired),
               list(date_diff('day', $1::DATE, d.service_date))
                   FILTER (WHERE {_OUTSIDE})
        FROM _ts_cand t JOIN _ts_ok USING (trip_id) JOIN _ts_days d USING (trip_id)
        GROUP BY ALL ORDER BY t.trip_id
        """,
        [period.start],
    ).fetchall()
    out: list[TripRow] = []
    for r in rows:
        trip_id, origin, stop1, stop2, dest, sold_pax = r[:6]
        trip_slots = (str(r[6]), str(r[7]), str(r[8]))
        n, worked, c1, c2, cancelled, diverted, quality = (int(x) for x in r[11:18])
        local, (lay1, lay2, travel), offsets, arr_day = usual[str(trip_id)]
        ok = n >= params.min_sample_days

        def rate(count: int, n: int = n, ok: bool = ok) -> float | None:
            return round(count / n, 6) if ok else None

        ends = ((origin, stop1), (stop1, stop2), (stop2, dest))
        trip = TwoStopTrip(
            itinerary_id=str(trip_id),
            route_id=f"{origin}-{dest}",
            legs=[
                TwoStopLeg(
                    origin=o,
                    dest=d,
                    airline=numbers[s][0],
                    flight_number=numbers[s][1],
                    share_of_days=numbers[s][2],
                    dep_local_min=local[2 * k],
                    arr_local_min=local[2 * k + 1],
                )
                for k, ((o, d), s) in enumerate(zip(ends, trip_slots, strict=True))
            ],
            connections=[
                TwoStopConnection(
                    airport=stop1,
                    layover_min=lay1,
                    min_connection_min=int(r[9]),
                    count_feasible=c1,
                    rate=rate(c1),
                    failed_here=n - c1,
                ),
                TwoStopConnection(
                    airport=stop2,
                    layover_min=lay2,
                    min_connection_min=int(r[10]),
                    count_feasible=c2,
                    rate=rate(c2),
                    failed_here=c1 - worked,
                ),
            ],
            travel_min=travel,
            arr_day_offset=arr_day,
            sold_passengers=int(sold_pax),
            status="ok" if ok else "insufficient_data",
            rate=rate(worked),
            paired_days=n,
            count_worked=worked,
            cancelled_days=cancelled,
            diverted_days=diverted,
            excluded_quality=quality,
            months=[
                TwoStopMonth(
                    month=m,
                    paired_days=p,
                    count_worked=w,
                    rate=round(w / p, 6) if p >= params.month_min_days else None,
                )
                for m in keys
                for p, w in [months.get((str(trip_id), m), (0, 0))]
            ],
        )
        paired, excluded, open_days = (day_mask(days or [], n_days) for days in r[18:21])
        out.append(TripRow(trip, trip_slots, offsets, paired, excluded, open_days))
    for t in ("_ts_cand", "_ts_days", "_ts_ok"):
        con.execute(f"DROP TABLE {t}")
    return out


def _period_months(period: DataPeriod) -> list[str]:
    out: list[str] = []
    y, m = period.start.year, period.start.month
    while (y, m) <= (period.end.year, period.end.month):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _months(con: duckdb.DuckDBPyConnection) -> dict[tuple[str, str], tuple[int, int]]:
    return {
        (str(t), str(m)): (int(p), int(w))
        for t, m, p, w in con.execute(
            """SELECT trip_id, strftime(service_date, '%Y-%m'), count(*),
                      count(*) FILTER (WHERE ok1 AND ok2)
               FROM _ts_days JOIN _ts_ok USING (trip_id) WHERE paired GROUP BY 1, 2"""
        ).fetchall()
    }


Usual = tuple[tuple[int, ...], tuple[int, int, int], tuple[int, int], int]


def _usual_schedules(con: duckdb.DuckDBPyConnection, flights: str) -> dict[str, Usual]:
    """The most frequent complete schedule over a trip's connecting days, ties to the earliest
    (research R4): six local times, (layover 1, layover 2, travel) in minutes, the days after
    the first flight's date on which the second and third leave, and those until the arrival."""
    # Local clock times: each flight-day's own, found by its exact scheduled instants. The local
    # date of arrival follows from the airport's clock difference to UTC, within 12 hours.
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE _ts_local AS
        SELECT DISTINCT ON (origin, dest, sched_dep_utc, sched_arr_utc)
               origin, dest, sched_dep_utc AS dep, sched_arr_utc AS arr,
               sched_dep_local_min AS dep_local, sched_arr_local_min AS arr_local,
               CAST(sched_arr_utc + to_minutes(
                   (sched_arr_local_min - date_part('hour', sched_arr_utc) * 60
                    - date_part('minute', sched_arr_utc) + 2160) % 1440 - 720) AS DATE) AS arr_date
        FROM {flights}
        ORDER BY ALL
        """
    )
    rows = con.execute(
        """
        WITH s AS (
            SELECT d.trip_id, a.dep_local AS d1, a.arr_local AS a1, b.dep_local AS d2,
                   b.arr_local AS a2, c.dep_local AS d3, c.arr_local AS a3,
                   CAST((epoch(d.dep2) - epoch(d.arr1)) // 60 AS INTEGER) AS lay1,
                   CAST((epoch(d.dep3) - epoch(d.arr2)) // 60 AS INTEGER) AS lay2,
                   CAST((epoch(d.arr3) - epoch(d.dep1)) // 60 AS INTEGER) AS travel,
                   date_diff('day', d.service_date, d.date2) AS o2,
                   date_diff('day', d.service_date, d.date3) AS o3,
                   date_diff('day', d.service_date, c.arr_date) AS o4,
                   count(*) AS n
            FROM _ts_days d
            JOIN _ts_ok USING (trip_id)
            JOIN _ts_cand t USING (trip_id)
            JOIN _ts_local a ON a.origin = t.origin AND a.dest = t.stop1
                            AND a.dep = d.dep1 AND a.arr = d.arr1
            JOIN _ts_local b ON b.origin = t.stop1 AND b.dest = t.stop2
                            AND b.dep = d.dep2 AND b.arr = d.arr2
            JOIN _ts_local c ON c.origin = t.stop2 AND c.dest = t.dest
                            AND c.dep = d.dep3 AND c.arr = d.arr3
            WHERE d.schedule = 'connects'
            GROUP BY ALL
        )
        SELECT * EXCLUDE (n) FROM s
        QUALIFY row_number() OVER (
            PARTITION BY trip_id
            ORDER BY n DESC, d1, a1, d2, a2, d3, a3, lay1, lay2, travel, o2, o3, o4
        ) = 1
        """
    ).fetchall()
    con.execute("DROP TABLE _ts_local")
    return {
        str(r[0]): (
            tuple(int(x) for x in r[1:7]),
            (int(r[7]), int(r[8]), int(r[9])),
            (int(r[10]), int(r[11])),
            int(r[12]),
        )
        for r in rows
    }


_DDL = (
    "CREATE TABLE two_stop_trips (itinerary_id VARCHAR PRIMARY KEY, route_id VARCHAR, "
    "slot1 VARCHAR, slot2 VARCHAR, slot3 VARCHAR, offset2 INTEGER, offset3 INTEGER, "
    "rate DOUBLE, paired_days INTEGER, paired_mask BLOB, "
    "excluded_mask BLOB, open_mask BLOB, document VARCHAR)",
    "CREATE TABLE two_stop_slots (airline VARCHAR, number INTEGER, slot_id VARCHAR, "
    "share DOUBLE, day_mask BLOB)",
)
_INDEXES = (
    "CREATE INDEX two_stop_slot1 ON two_stop_trips (slot1)",
    "CREATE INDEX two_stop_route ON two_stop_trips (route_id)",
)


def write_tables(
    con: duckdb.DuckDBPyConnection,
    source: duckdb.DuckDBPyConnection,
    trips: Sequence[TripRow],
    *,
    slots: str,
    slots_days: str,
    period: DataPeriod,
) -> dict[str, int]:
    """Write the two tables into the API database ``con``. ``two_stop_slots`` indexes the
    numbers of the trips' slots, as ``flight_slots`` does for one-stop itineraries."""
    n_days = period_days(period)
    for table in TWO_STOP_TABLES:
        con.execute(f"DROP TABLE IF EXISTS {table}")
    for sql in _DDL:
        con.execute(sql)
    insert_rows(
        con,
        "two_stop_trips",
        [
            (
                t.trip.itinerary_id,
                t.trip.route_id,
                *t.slots,
                *t.day_offsets,
                t.trip.rate,
                t.trip.paired_days,
                t.paired_mask,
                t.excluded_mask,
                t.open_mask,
                t.trip.model_dump_json(),
            )
            for t in trips
        ],
    )
    used = sorted({s for t in trips for s in t.slots})
    source.execute("CREATE OR REPLACE TEMP TABLE _ts_used (slot_id VARCHAR)")
    insert_rows(source, "_ts_used", [(s,) for s in used])
    numbers = source.execute(
        f"""
        SELECT d.marketing_airline, d.flight_number::INTEGER, d.slot_id,
               count(DISTINCT d.service_date) / any_value(s.scheduled_days),
               list(DISTINCT date_diff('day', ?::DATE, d.service_date) ORDER BY 1)
        FROM {slots_days} d JOIN _ts_used USING (slot_id) JOIN {slots} s USING (slot_id)
        GROUP BY 1, 2, 3 ORDER BY 1, 2, 3
        """,
        [period.start],
    ).fetchall()
    source.execute("DROP TABLE _ts_used")
    insert_rows(
        con,
        "two_stop_slots",
        [
            (str(a), int(n), str(s), float(share), day_mask(days, n_days))
            for a, n, s, share, days in numbers
        ],
    )
    for sql in _INDEXES:
        con.execute(sql)
    return {"two_stop_trips": len(trips), "two_stop_slots": len(numbers)}


def add_to_database(
    database: Path,
    source: duckdb.DuckDBPyConnection,
    trips: Sequence[TripRow],
    params: TwoStopParameters,
    airports: Sequence[AirportInfo],
    *,
    slots: str = "slots",
    slots_days: str = "slots_days",
) -> dict[str, int]:
    """Add (or replace) the two-stop tables in a finished API database, the airports it does
    not name yet, and ``meta.two_stop``. The data version is left as it is (D8)."""
    con = duckdb.connect(str(database))
    try:
        [(document,)] = con.execute("SELECT document FROM meta").fetchall()
        meta = json.loads(document)
        period = DataPeriod.model_validate(meta["period"])
        counts = write_tables(con, source, trips, slots=slots, slots_days=slots_days, period=period)
        if airports:
            con.executemany(
                "INSERT OR IGNORE INTO airports VALUES (?, ?, ?, ?, ?)",
                [(a.code, a.name, a.city, a.lat, a.lon) for a in airports],
            )
        meta["two_stop"] = params.model_dump(mode="json")
        meta["measurements"] = {**meta.get("measurements", {}), **counts}
        con.execute("UPDATE meta SET document = ?", [json.dumps(meta, sort_keys=True)])
        con.execute("CHECKPOINT")
        return counts
    finally:
        con.close()


def table_problems(con: duckdb.DuckDBPyConnection, meta: ServeMeta) -> list[str]:
    """Every stored trip against its model (which checks that its counts add up, SC-002) and
    its own columns."""
    tables = {str(t) for (t,) in con.execute("SELECT table_name FROM duckdb_tables()").fetchall()}
    missing = [t for t in TWO_STOP_TABLES if t not in tables]
    if missing:
        return [f"two-stop tables missing: {missing}"]
    if meta.two_stop is None:
        return ["meta has no two-stop parameters"]
    out: list[str] = []
    codes = {str(c) for (c,) in con.execute("SELECT code FROM airports").fetchall()}
    indexed = {
        str(s) for (s,) in con.execute("SELECT DISTINCT slot_id FROM two_stop_slots").fetchall()
    }
    used: set[str] = set()
    for iid, route_id, s1, s2, s3, rate, paired, mask, excluded, document in con.execute(
        "SELECT itinerary_id, route_id, slot1, slot2, slot3, rate, paired_days, paired_mask, "
        "excluded_mask, document FROM two_stop_trips"
    ).fetchall():
        used |= {str(s1), str(s2), str(s3)}
        try:
            t = TwoStopTrip.model_validate_json(document)
        except ValueError as exc:
            out.append(f"{iid}: invalid document: {exc}")
            continue
        if (t.itinerary_id, t.route_id, t.rate, t.paired_days) != (iid, route_id, rate, paired):
            out.append(f"{iid}: columns differ from its document")
        if mask_count(bytes(mask)) != paired:
            out.append(f"{iid}: paired_mask does not hold {paired} days")
        if mask_count(bytes(excluded)) != t.excluded_quality:
            out.append(f"{iid}: excluded_mask does not hold {t.excluded_quality} days")
        if (t.status == "ok") != (paired >= meta.two_stop.min_sample_days):
            out.append(f"{iid}: status does not follow the minimum sample")
        if t.sold_passengers < meta.two_stop.min_sold_passengers:
            out.append(f"{iid}: below the sold minimum")
        unknown = {leg.origin for leg in t.legs} | {t.legs[2].dest}
        if unknown - codes:
            out.append(f"{iid}: airports missing {sorted(unknown - codes)}")
    if used != indexed:
        out.append("two_stop_slots do not index exactly the trips' slots")
    return out


def recount_problems(
    database: Path,
    source: duckdb.DuckDBPyConnection,
    *,
    max_layover: int,
    flights: str = "flights",
    slots_days: str = "slots_days",
    sample: int = 250,
) -> list[str]:
    """SC-001: about ``sample`` trips recounted from the flight data, day by day in Python, with
    none of the SQL above. Returns the trips whose counts differ."""
    con = duckdb.connect(str(database), read_only=True)
    try:
        rows = con.execute(
            "SELECT slot1, slot2, slot3, document FROM two_stop_trips ORDER BY itinerary_id"
        ).fetchall()
        [(meta,)] = con.execute("SELECT document FROM meta").fetchall()
    finally:
        con.close()
    info = ServeMeta.model_validate_json(meta)
    if info.two_stop is None:
        return ["meta has no two-stop parameters"]
    cutoff = dt.timedelta(minutes=info.two_stop.boarding_cutoff_min)
    step = max(1, len(rows) // sample)
    out: list[str] = []
    cache: dict[str, dict[dt.date, tuple[Any, ...]]] = {}

    def flown(slot: str) -> dict[dt.date, tuple[Any, ...]]:
        if slot not in cache:
            days: dict[dt.date, tuple[Any, ...]] = {}
            for date, *rest in source.execute(
                f"""SELECT f.service_date, f.sched_dep_utc, f.sched_arr_utc, f.actual_dep_utc,
                           f.actual_arr_utc, f.cancelled, f.diverted, f.quality_flag
                    FROM {slots_days} d JOIN {flights} f
                      USING (marketing_airline, flight_number, origin, dest, service_date)
                    WHERE d.slot_id = ? AND f.quality_flag <> 'duplicate'""",
                [slot],
            ).fetchall():
                if date not in days or rest[-1] == "ok":
                    days[date] = tuple(rest)
            cache[slot] = days
        return cache[slot]

    def following(slot: str, arrival: dt.datetime, minimum: int) -> tuple[Any, ...] | None:
        """The slot's first flight that leaves at least ``minimum`` after ``arrival``."""
        earliest = arrival + dt.timedelta(minutes=minimum)
        later = [f for f in flown(slot).values() if f[0] >= earliest]
        best = min(later, key=lambda f: f[0], default=None)
        if best is None or best[0] > arrival + dt.timedelta(minutes=max_layover):
            return None
        return best

    for s1, s2, s3, document in rows[::step]:
        trip = TwoStopTrip.model_validate_json(document)
        m1, m2 = (c.min_connection_min for c in trip.connections)
        counts = [0, 0, 0, 0]  # paired, worked, failed at the first stop, at the second
        for date, a in flown(str(s1)).items():
            if not info.period.start <= date <= info.period.end:
                continue
            b = following(str(s2), a[1], m1)
            c = following(str(s3), b[1], m2) if b else None
            if b is None or c is None or any(f[6] != "ok" for f in (a, b, c)):
                continue

            def works(x: tuple[Any, ...], y: tuple[Any, ...], minimum: int) -> bool:
                if x[4] or x[5] or y[4] or y[5]:
                    return False
                return bool(y[2] - x[3] >= cutoff + dt.timedelta(minutes=minimum))

            first, second = works(a, b, m1), works(b, c, m2)
            counts[0] += 1
            counts[1 if first and second else 3 if first else 2] += 1
        want = [
            trip.paired_days,
            trip.count_worked,
            trip.connections[0].failed_here,
            trip.connections[1].failed_here,
        ]
        if counts != want:
            out.append(f"{trip.itinerary_id}: stored {want}, recounted {counts}")
    return out

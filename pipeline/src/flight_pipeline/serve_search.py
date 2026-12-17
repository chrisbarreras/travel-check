"""Search tables of the API database (specs/007-route-search research R2-R4, data-model.md).

``build`` adds three tables to a finished API database:

- ``flight_numbers``: every (airline, number) in the on-time data for the period;
- ``flight_slots``: for each number and each schedule slot of a covered itinerary that
  carried it, the days it did, as a bit set over the period (``day_mask``);
- ``search_itineraries``: one row per covered itinerary, every value copied from its own
  route document, with its paired days as a bit set (``paired_mask``).

The route documents and ``meta.data_version`` are left unchanged: the tables index numbers
that already exist (decision D8).
"""

from __future__ import annotations

import gzip
import json
from collections.abc import Iterable, Sequence
from dataclasses import astuple, dataclass, fields
from pathlib import Path
from typing import Any

import duckdb

from flight_pipeline.api_models import ApiRoute, SearchParameters
from flight_pipeline.fallbacks import PARAMETERS, pool_rows
from flight_pipeline.showcase.models import AirportInfo, DataPeriod, ShowcaseItinerary

SEARCH_TABLES = (
    "flight_numbers",
    "flight_slots",
    "search_itineraries",
    "flight_records",
    "hub_pools",
)


def period_days(period: DataPeriod) -> int:
    return (period.end - period.start).days + 1


def mask_bytes(n_days: int) -> int:
    return (n_days + 7) // 8


def day_mask(days: Iterable[int], n_days: int) -> bytes:
    """A bit set over the period's days: bit ``i % 8`` of byte ``i // 8`` is day ``i``."""
    out = bytearray(mask_bytes(n_days))
    for d in days:
        if not 0 <= d < n_days:
            raise ValueError(f"day {d} is outside the period of {n_days} days")
        out[d // 8] |= 1 << (d % 8)
    return bytes(out)


def mask_has(mask: bytes, day: int) -> bool:
    return 0 <= day < len(mask) * 8 and bool(mask[day // 8] >> (day % 8) & 1)


def mask_count(mask: bytes) -> int:
    return int.from_bytes(mask, "little").bit_count()


def mask_offsets(mask: bytes) -> list[int]:
    return [i for i in range(len(mask) * 8) if mask_has(mask, i)]


@dataclass(frozen=True)
class FlightSlotRow:
    airline: str
    number: int
    slot_id: str
    days: int
    share: float
    day_mask: bytes


def flight_slot_row(
    airline: str,
    number: int,
    slot_id: str,
    offsets: Iterable[int],
    *,
    scheduled_days: int,
    n_days: int,
) -> FlightSlotRow:
    days = sorted(set(offsets))
    if not days:
        raise ValueError(f"{airline}{number} on {slot_id}: no days")
    if len(days) > scheduled_days:
        raise ValueError(
            f"{airline}{number} on {slot_id}: {len(days)} days, more than the slot's "
            f"{scheduled_days} scheduled days"
        )
    return FlightSlotRow(
        airline=airline,
        number=number,
        slot_id=slot_id,
        days=len(days),
        share=len(days) / scheduled_days,
        day_mask=day_mask(days, n_days),
    )


def date_line_days(origin: str, hub: str, airports: Iterable[AirportInfo]) -> int:
    """The calendar day gained or lost by crossing the date line on the first flight: -1 from
    Guam or Saipan, 1 to them, else 0. They are the only airports of the U.S. domestic data
    in the eastern hemisphere. A missing airport is an error."""
    east = {a.code: a.lon > 0 for a in airports}
    return int(east[hub]) - int(east[origin])


def outbound_day_offset(schedule: Any, date_line: int = 0) -> int:
    """Days from the inbound flight's service date to the outbound flight's, from the usual
    schedule (review round 1): 0 for a same-day connection, 1 when the outbound leaves the
    next day, -1 when it is dated the day before, across the date line. Local clock times are
    at each airport, so the origin-to-hub clock difference is recovered from the inbound
    flight's duration first. Clocks alone give it within half a day either way: Guam's 20
    hours ahead of Honolulu look like 4 behind, so ``date_line`` adds the day."""
    dep, inbound = schedule.dep_local_min, schedule.inbound_min
    shift = ((dep + inbound - schedule.hub_arr_local_min + 720) % 1440) - 720
    return (dep - shift + inbound + schedule.layover_min) // 1440 + date_line


@dataclass(frozen=True)
class SearchRow:
    itinerary_id: str
    route_id: str
    origin: str
    hub: str
    dest: str
    slot_in: str
    slot_out: str
    airline: str
    airline_out: str
    dep_local_min: int
    arr_local_min: int
    layover_min: int
    hub_arr_local_min: int
    out_day_offset: int
    status: str
    rate: float | None
    paired_days: int
    count_feasible: int
    month_keys: list[str]
    month_status: list[str]
    month_paired: list[int]
    month_rate: list[float | None]
    paired_mask: bytes
    not_counted: list[int]
    outside: list[int]


def other_days(con: duckdb.DuckDBPyConnection) -> dict[str, tuple[list[int], list[int]]]:
    """Each itinerary's days that are scheduled but not counted, and those reaching outside
    the data (specs/011 FR-009)."""
    return {
        str(i): ([int(d) for d in a], [int(d) for d in b])
        for i, a, b in con.execute(
            "SELECT itinerary_id, not_counted, outside FROM other_days"
        ).fetchall()
    }


def search_row(
    it: ShowcaseItinerary,
    route_id: str,
    slot_in: str,
    slot_out: str,
    n_days: int,
    not_counted: Sequence[int] = (),
    outside: Sequence[int] = (),
    *,
    date_line: int = 0,
) -> SearchRow:
    origin, dest = route_id.split("-")
    return SearchRow(
        itinerary_id=it.itinerary_id,
        route_id=route_id,
        origin=origin,
        hub=it.hub,
        dest=dest,
        slot_in=slot_in,
        slot_out=slot_out,
        airline=it.airline,
        airline_out=it.airline_out,
        dep_local_min=it.schedule.dep_local_min,
        arr_local_min=it.schedule.arr_local_min,
        layover_min=it.schedule.layover_min,
        hub_arr_local_min=it.schedule.hub_arr_local_min,
        out_day_offset=outbound_day_offset(it.schedule, date_line),
        status=it.result.status,
        rate=it.result.rate,
        paired_days=it.result.paired_days,
        count_feasible=it.result.count_feasible,
        month_keys=[m.month for m in it.monthly],
        month_status=[m.status for m in it.monthly],
        month_paired=[m.paired_days for m in it.monthly],
        month_rate=[m.rate for m in it.monthly],
        paired_mask=day_mask(it.daily.day_offset, n_days),
        not_counted=list(not_counted),
        outside=list(outside),
    )


_DDL = (
    "CREATE TABLE flight_numbers (airline VARCHAR, number INTEGER)",
    "CREATE TABLE flight_slots (airline VARCHAR, number INTEGER, slot_id VARCHAR, "
    "days INTEGER, share DOUBLE, day_mask BLOB)",
    "CREATE TABLE search_itineraries (itinerary_id VARCHAR PRIMARY KEY, route_id VARCHAR, "
    "origin VARCHAR, hub VARCHAR, dest VARCHAR, slot_in VARCHAR, slot_out VARCHAR, "
    "airline VARCHAR, airline_out VARCHAR, dep_local_min INTEGER, arr_local_min INTEGER, "
    "layover_min INTEGER, hub_arr_local_min INTEGER, out_day_offset INTEGER, status VARCHAR, "
    "rate DOUBLE, paired_days INTEGER, count_feasible INTEGER, month_keys VARCHAR[], "
    "month_status VARCHAR[], month_paired INTEGER[], month_rate DOUBLE[], paired_mask BLOB, "
    "not_counted INTEGER[], outside INTEGER[])",
    # specs/008-coverage-fallbacks research R1, R2
    "CREATE TABLE flight_records (airline VARCHAR, number INTEGER, origin VARCHAR, "
    "dest VARCHAR, scheduled_days INTEGER, on_time INTEGER, cancelled INTEGER, "
    "diverted INTEGER, excluded INTEGER, dep_local_min INTEGER, arr_local_min INTEGER)",
    "CREATE TABLE hub_pools (hub VARCHAR, band VARCHAR, time_of_day VARCHAR, "
    "itineraries INTEGER, paired_days INTEGER, feasible INTEGER)",
)
_INDEXES = (
    "CREATE INDEX search_slot_in ON search_itineraries (slot_in)",
    "CREATE INDEX search_slot_out ON search_itineraries (slot_out)",
    "CREATE INDEX search_route ON search_itineraries (route_id)",
)


def flight_record_rows(
    source: duckdb.DuckDBPyConnection, flights: str, on_time_minutes: int
) -> list[tuple[Any, ...]]:
    """One row per marketing airline, number, origin and destination (research R1): days
    scheduled; arrivals less than ``on_time_minutes`` after schedule (the DOT standard: 15
    minutes late is late; review round 1); cancellations; diversions; days with no arrival
    time though neither cancelled nor diverted; and the usual scheduled local times, the
    most frequent departure and arrival together, with ties to the earliest: a median breaks
    across midnight, and choosing each alone can mix two schedules (review round 4).
    Sorted by airline and number."""
    return [
        tuple(r)
        for r in source.execute(
            f"""
            WITH counts AS (
                SELECT marketing_airline, flight_number::INTEGER AS flight_number, origin, dest,
                       count(*)::INTEGER AS scheduled,
                       count(*) FILTER (WHERE NOT cancelled AND NOT diverted
                           AND actual_arr_utc IS NOT NULL
                           AND actual_arr_utc < sched_arr_utc + to_minutes(?))::INTEGER AS on_time,
                       count(*) FILTER (WHERE cancelled)::INTEGER AS cancelled,
                       count(*) FILTER (WHERE diverted AND NOT cancelled)::INTEGER AS diverted,
                       count(*) FILTER (WHERE NOT cancelled AND NOT diverted
                           AND actual_arr_utc IS NULL)::INTEGER AS excluded
                FROM {flights} GROUP BY 1, 2, 3, 4
            ),
            schedules AS (
                SELECT marketing_airline, flight_number::INTEGER AS flight_number, origin, dest,
                       sched_dep_local_min AS dep, sched_arr_local_min AS arr, count(*) AS c
                FROM {flights} GROUP BY ALL
            ),
            usual AS (
                SELECT marketing_airline, flight_number, origin, dest, dep, arr
                FROM schedules
                QUALIFY row_number() OVER (
                    PARTITION BY marketing_airline, flight_number, origin, dest
                    ORDER BY c DESC, dep, arr
                ) = 1
            )
            SELECT k.marketing_airline, k.flight_number, k.origin, k.dest, k.scheduled,
                   k.on_time, k.cancelled, k.diverted, k.excluded, usual.dep::INTEGER,
                   usual.arr::INTEGER
            FROM counts k
            JOIN usual USING (marketing_airline, flight_number, origin, dest)
            ORDER BY 1, 2, 3, 4
            """,
            [on_time_minutes],
        ).fetchall()
    ]


def record_recount_problems(
    database: Path, source: duckdb.DuckDBPyConnection, flights: str = "flights", every: int = 50
) -> list[str]:
    """specs/008 SC-002: every ``every``-th flight record, recounted from the on-time data
    with a query written apart from ``flight_record_rows`` (``ArrDelay < 15`` in minutes);
    and every record's usual times, which must be one schedule the leg flew, and none flown
    more often (review round 4)."""
    con = duckdb.connect(str(database), read_only=True)
    try:
        stored = con.execute(
            "SELECT airline, number, origin, dest, scheduled_days, on_time, cancelled, "
            "diverted, excluded FROM flight_records ORDER BY airline, number, origin, dest"
        ).fetchall()
        times = con.execute(
            "SELECT airline, number, origin, dest, dep_local_min, arr_local_min FROM flight_records"
        ).fetchall()
    finally:
        con.close()
    sample = stored[::every]
    if not sample:
        return []
    source.execute(
        "CREATE OR REPLACE TEMP TABLE _recount_keys "
        "(airline VARCHAR, number INTEGER, origin VARCHAR, dest VARCHAR)"
    )
    insert_rows(source, "_recount_keys", [tuple(r[:4]) for r in sample])
    recount = {
        tuple(r[:4]): tuple(r[4:])
        for r in source.execute(
            f"""
            SELECT f.marketing_airline, f.flight_number::INTEGER, f.origin, f.dest,
                   count(*),
                   sum(CASE WHEN f.cancelled OR f.diverted OR f.actual_arr_utc IS NULL THEN 0
                            WHEN date_diff('minute', f.sched_arr_utc, f.actual_arr_utc) < 15
                            THEN 1 ELSE 0 END),
                   sum(CASE WHEN f.cancelled THEN 1 ELSE 0 END),
                   sum(CASE WHEN f.diverted AND NOT f.cancelled THEN 1 ELSE 0 END),
                   sum(CASE WHEN NOT f.cancelled AND NOT f.diverted
                            AND f.actual_arr_utc IS NULL THEN 1 ELSE 0 END)
            FROM {flights} f
            JOIN _recount_keys k ON k.airline = f.marketing_airline
                AND k.number = f.flight_number AND k.origin = f.origin AND k.dest = f.dest
            GROUP BY 1, 2, 3, 4
            """
        ).fetchall()
    }
    source.execute("DROP TABLE _recount_keys")
    out: list[str] = []
    for r in sample:
        want = tuple(int(x) for x in recount.get(tuple(r[:4]), ()))
        if want != tuple(int(x) for x in r[4:]):
            out.append(f"{r[0]}{r[1]} {r[2]}-{r[3]}: record {tuple(r[4:])} but recount {want}")
    flown: dict[tuple[Any, ...], dict[tuple[int, int], int]] = {}
    for a, n, o, d, dep, arr, c in source.execute(
        f"SELECT marketing_airline, flight_number::INTEGER, origin, dest, sched_dep_local_min, "
        f"sched_arr_local_min, count(*) FROM {flights} GROUP BY ALL"
    ).fetchall():
        flown.setdefault((a, n, o, d), {})[(int(dep), int(arr))] = int(c)
    for a, n, o, d, dep, arr in times:
        schedules = flown.get((a, n, o, d), {})
        if not schedules or schedules.get((dep, arr), 0) < max(schedules.values()):
            out.append(f"{a}{n} {o}-{d}: usual times {dep} to {arr} are not its usual schedule")
    return out


def insert_rows(con: duckdb.DuckDBPyConnection, table: str, rows: list[tuple[Any, ...]]) -> None:
    """Insert many rows at once: each column goes in as one list and the lists are zipped
    by ``unnest`` (``executemany`` inserts one row at a time)."""
    if not rows:
        return
    columns = [list(c) for c in zip(*rows, strict=True)]
    names = [str(r[0]) for r in con.execute(f"DESCRIBE {table}").fetchall()]
    types = [str(r[1]) for r in con.execute(f"DESCRIBE {table}").fetchall()]
    select = ", ".join(f"unnest(?::{t}[]) AS {n}" for n, t in zip(names, types, strict=True))
    con.execute(f"INSERT INTO {table} SELECT {select}", columns)


def build(
    database: Path,
    source: duckdb.DuckDBPyConnection,
    *,
    itineraries: str = "itineraries",
    slots: str = "slots",
    slots_days: str = "slots_days",
    flights: str = "flights",
    params: SearchParameters = PARAMETERS,
    progress: Any = None,
) -> dict[str, int]:
    """Add (or replace) the search tables in ``database``. ``source`` holds the stage
    outputs as tables: ``itineraries`` (itinerary_id, inbound_slot, outbound_slot),
    ``slots`` (slot_id, scheduled_days) and ``slots_days`` (slot_id, service_date,
    marketing_airline, flight_number) and ``flights`` (the normalized on-time records, for
    each flight's own record; specs/008). Returns the row counts, which are also added to
    ``meta.measurements`` with the schema version set to ``SCHEMA_VERSION``."""
    from flight_pipeline.serve import SCHEMA_VERSION

    con = duckdb.connect(str(database))
    try:
        [(meta_doc,)] = con.execute("SELECT document FROM meta").fetchall()
        meta = json.loads(meta_doc)
        period = DataPeriod.model_validate(meta["period"])
        n_days = period_days(period)

        slot_of = {
            str(i): (str(a), str(b))
            for i, a, b in source.execute(
                f"SELECT itinerary_id, inbound_slot, outbound_slot FROM {itineraries}"
            ).fetchall()
        }
        others = other_days(con)
        search: list[tuple[Any, ...]] = []
        route_ids = [
            str(r)
            for (r,) in con.execute("SELECT route_id FROM routes ORDER BY route_id").fetchall()
        ]
        for n, route_id in enumerate(route_ids, 1):
            [(gz,)] = con.execute(
                "SELECT document_gz FROM routes WHERE route_id = ?", [route_id]
            ).fetchall()
            doc = ApiRoute.model_validate_json(gzip.decompress(gz))
            for it in doc.route.itineraries:
                if it.itinerary_id not in slot_of:
                    raise ValueError(f"{it.itinerary_id}: not in the itineraries table")
                s_in, s_out = slot_of[it.itinerary_id]
                other = others.get(it.itinerary_id, ([], []))
                crossed = date_line_days(route_id[:3], it.hub, doc.airports)
                row = search_row(it, route_id, s_in, s_out, n_days, *other, date_line=crossed)
                search.append(astuple(row))
            if progress is not None and n % 2000 == 0:
                progress(f"serve-search: {n}/{len(route_ids)} routes read")
        search.sort(key=lambda r: r[0])
        used = sorted({r[5] for r in search} | {r[6] for r in search})

        source.execute("CREATE OR REPLACE TEMP TABLE _search_used (slot_id VARCHAR)")
        insert_rows(source, "_search_used", [(s,) for s in used])
        scheduled = {
            str(s): int(d)
            for s, d in source.execute(
                f"SELECT s.slot_id, s.scheduled_days FROM {slots} s "
                "JOIN _search_used u USING (slot_id)"
            ).fetchall()
        }
        grouped = source.execute(
            f"""
            SELECT d.marketing_airline, d.flight_number::INTEGER, d.slot_id,
                   list(DISTINCT date_diff('day', ?::DATE, d.service_date) ORDER BY 1)
            FROM {slots_days} d JOIN _search_used u USING (slot_id)
            GROUP BY 1, 2, 3 ORDER BY 1, 2, 3
            """,
            [period.start],
        ).fetchall()
        flight_slots = [
            astuple(
                flight_slot_row(
                    str(a), int(num), str(s), offs, scheduled_days=scheduled[str(s)], n_days=n_days
                )
            )
            for a, num, s, offs in grouped
        ]
        numbers = source.execute(
            f"SELECT DISTINCT marketing_airline, flight_number::INTEGER FROM {slots_days} "
            "ORDER BY 1, 2"
        ).fetchall()
        source.execute("DROP TABLE _search_used")
        records = flight_record_rows(source, flights, params.on_time_minutes)
        pools = pool_rows(
            (str(r[3]), int(r[11]), int(r[12]), int(r[16]), int(r[17])) for r in search
        )

        for table in SEARCH_TABLES:
            con.execute(f"DROP TABLE IF EXISTS {table}")
        for sql in _DDL:
            con.execute(sql)
        insert_rows(con, "flight_numbers", [tuple(r) for r in numbers])
        insert_rows(con, "flight_slots", flight_slots)
        insert_rows(con, "search_itineraries", search)
        insert_rows(con, "flight_records", records)
        insert_rows(con, "hub_pools", [tuple(r) for r in pools])
        for sql in _INDEXES:
            con.execute(sql)

        counts = {
            "search_flight_numbers": len(numbers),
            "search_flight_slots": len(flight_slots),
            "search_itineraries": len(search),
            "search_flight_records": len(records),
            "search_hub_pools": len(pools),
        }
        meta["search"] = params.model_dump(mode="json")
        meta["schema_version"] = SCHEMA_VERSION
        meta["measurements"] = {**meta.get("measurements", {}), **counts}
        con.execute("DELETE FROM meta")
        con.execute(
            "INSERT INTO meta VALUES (?, ?)", [SCHEMA_VERSION, json.dumps(meta, sort_keys=True)]
        )
        con.execute("CHECKPOINT")
        return counts
    finally:
        con.close()


SEARCH_COLUMNS = tuple(f.name for f in fields(SearchRow))


def split_flight_number(code: str) -> tuple[str, int]:
    """``"DL1565"`` → ``("DL", 1565)``."""
    return code[:2], int(code[2:])


def source_from_routes(
    con: duckdb.DuckDBPyConnection, routes: Iterable[Any], period: DataPeriod
) -> None:
    """Stage-output tables for a database built from published route files only (tests and
    the API fixture), where the daily flight records are not at hand. Each itinerary's
    slots are named after its id's parts (``LIT-ATL:DL0530``; an id without them gets
    slots of its own), and each slot carries its
    usual number (``find.legs``) on the itinerary's paired days; a slot whose usual share is
    below 1 gets proportionally more scheduled days."""
    days: dict[tuple[str, str, int], set[int]] = {}
    scheduled: dict[str, int] = {}
    pairs: list[tuple[str, str, str]] = []
    times: dict[str, tuple[str, str, int, int]] = {}
    for route in routes:
        for it in route.itineraries:
            ends, _, parts = it.itinerary_id.partition(":")
            origin, hub, dest = ends.split("-")
            first, plus, second = parts.partition("+")
            if plus:
                slot_in, slot_out = f"{origin}-{hub}:{first}", f"{hub}-{dest}:{second}"
            else:  # a synthetic id without slot parts: slots of its own
                slot_in, slot_out = f"{it.itinerary_id}:in", f"{it.itinerary_id}:out"
            pairs.append((it.itinerary_id, slot_in, slot_out))
            sch = it.schedule
            times.setdefault(slot_in, (origin, hub, sch.dep_local_min, sch.hub_arr_local_min))
            times.setdefault(slot_out, (hub, dest, sch.hub_dep_local_min, sch.arr_local_min))
            for slot, leg in zip((slot_in, slot_out), it.find.legs, strict=False):
                airline, number = split_flight_number(leg.flight_number)
                offs = days.setdefault((slot, airline, number), set())
                offs.update(it.daily.day_offset)
                need = round(len(offs) / leg.share_of_days) if leg.share_of_days else len(offs)
                scheduled[slot] = max(scheduled.get(slot, 0), need, len(offs))
    con.execute(
        "CREATE OR REPLACE TABLE itineraries "
        "(itinerary_id VARCHAR, inbound_slot VARCHAR, outbound_slot VARCHAR)"
    )
    insert_rows(con, "itineraries", pairs)
    con.execute("CREATE OR REPLACE TABLE slots (slot_id VARCHAR, scheduled_days INTEGER)")
    insert_rows(con, "slots", sorted(scheduled.items()))
    con.execute(
        "CREATE OR REPLACE TEMP TABLE _slot_offsets (slot_id VARCHAR, "
        "marketing_airline VARCHAR, flight_number INTEGER, offsets INTEGER[])"
    )
    insert_rows(
        con,
        "_slot_offsets",
        [(slot, a, n, sorted(offs)) for (slot, a, n), offs in sorted(days.items())],
    )
    con.execute(
        "CREATE OR REPLACE TABLE slots_days AS SELECT slot_id, "
        "?::DATE + unnest(offsets) AS service_date, marketing_airline, flight_number "
        "FROM _slot_offsets",
        [period.start],
    )
    con.execute("DROP TABLE _slot_offsets")
    con.execute(
        "CREATE OR REPLACE TABLE slot_times (slot_id VARCHAR, origin VARCHAR, dest VARCHAR, "
        "dep_local_min INTEGER, arr_local_min INTEGER)"
    )
    insert_rows(con, "slot_times", [(k, *v) for k, v in sorted(times.items())])
    flights_from_slots(con)


def flights_from_slots(con: duckdb.DuckDBPyConnection) -> None:
    """A ``flights`` table for a synthetic source: one flight per number, leg and day (slots
    can share a number and leg; the first slot's is kept), at the slot's usual times (clock
    times read as UTC), arriving 30 minutes late on every fifth day of the year and on time
    otherwise. Run again after changing ``slots_days``. A slot without times (one on no
    itinerary) flies 08:00 to 10:00 between placeholder airports."""
    con.execute(
        """
        CREATE OR REPLACE TABLE flights AS
        SELECT DISTINCT ON (d.marketing_airline, d.flight_number, d.service_date,
                            coalesce(t.origin, 'AAA'), coalesce(t.dest, 'BBB'))
               d.marketing_airline, d.flight_number::INTEGER AS flight_number, d.service_date,
               coalesce(t.origin, 'AAA') AS origin, coalesce(t.dest, 'BBB') AS dest,
               coalesce(t.dep_local_min, 480) AS sched_dep_local_min,
               coalesce(t.arr_local_min, 600) AS sched_arr_local_min,
               d.service_date + to_minutes(coalesce(t.arr_local_min, 600)
                   + CASE WHEN coalesce(t.arr_local_min, 600) < coalesce(t.dep_local_min, 480)
                          THEN 1440 ELSE 0 END) AS sched_arr_utc,
               d.service_date + to_minutes(coalesce(t.arr_local_min, 600)
                   + CASE WHEN coalesce(t.arr_local_min, 600) < coalesce(t.dep_local_min, 480)
                          THEN 1440 ELSE 0 END
                   + CASE WHEN dayofyear(d.service_date) % 5 = 0 THEN 30 ELSE 0 END)
                   AS actual_arr_utc,
               false AS cancelled, false AS diverted
        FROM slots_days d LEFT JOIN slot_times t USING (slot_id)
        ORDER BY d.marketing_airline, d.flight_number, d.service_date, 4, 5, d.slot_id
        """
    )

"""The API database (specs/006-risk-api research R2, data-model.md "Database file").

One read-only DuckDB file holds every covered route as its complete API response
(``ApiRoute``): canonical JSON bytes (``stable_bytes``), gzip-compressed with a fixed header.
The API returns those bytes as they are. A DuckDB file's own bytes are not guaranteed to be
the same on every write, so reproducibility is checked on a digest of the *contents*
(``content_digest``); the file's sha256 only checks a download.
"""

from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
from pydantic import BaseModel, ConfigDict

from flight_pipeline.api_models import (
    ApiRoute,
    DataVersion,
    SearchParameters,
    TwoStopParameters,
    route_airport_codes,
)
from flight_pipeline.showcase.models import AirportInfo, Assumptions, DataPeriod, RouteFile
from flight_pipeline.showcase.publish import stable_bytes

# 1.1.0 adds the search tables (specs/007-route-search data-model.md); 1.2.0 the flight
# records and hub pools (specs/008-coverage-fallbacks data-model.md); 1.3.0 the trips with two
# stops (specs/010-multi-stop data-model.md); 1.4.0 the days that are not counted or not known
# (specs/011-more-data contracts/api.md).
SCHEMA_VERSION = "1.4.0"
DATABASE_NAME = "api/travelcheck.duckdb"


class ServeMeta(BaseModel):
    """The ``meta`` row: what the data is and what the run measured (FR-003)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str
    data_version: DataVersion
    built_at: str
    period: DataPeriod
    assumptions: Assumptions  # the published ones: cutoff and minimum sample for rates
    measurements: dict[str, Any]
    # The search step's fallback parameters (specs/008, decision D24).
    search: SearchParameters | None = None
    # The rules of two-stop trips (specs/010, decision D37).
    two_stop: TwoStopParameters | None = None


@dataclass(frozen=True)
class RouteDoc:
    """One route's row: identity, counts and its complete response bytes."""

    route_id: str
    origin: str
    dest: str
    hubs: tuple[str, ...]
    itinerary_count: int
    showcase: bool
    document: bytes  # stable_bytes(ApiRoute)

    @property
    def document_gz(self) -> bytes:
        return gzip.compress(self.document, compresslevel=9, mtime=0)


def route_doc(
    route: RouteFile,
    airports: Mapping[str, AirportInfo],
    version: DataVersion,
    *,
    showcase: bool,
) -> RouteDoc:
    """The response for one route, validated as ``ApiRoute``."""
    codes = route_airport_codes(route)
    missing = [c for c in codes if c not in airports]
    if missing:
        raise ValueError(f"{route.route_id}: no airport data for {missing}")
    api = ApiRoute(data_version=version, route=route, airports=[airports[c] for c in codes])
    origin, dest = route.route_id.split("-")
    return RouteDoc(
        route_id=route.route_id,
        origin=origin,
        dest=dest,
        hubs=tuple(sorted({i.hub for i in route.itineraries})),
        itinerary_count=len(route.itineraries),
        showcase=showcase,
        document=stable_bytes(api),
    )


_TABLES = (
    "CREATE TABLE meta (schema_version VARCHAR, document VARCHAR)",
    "CREATE TABLE airports (code VARCHAR PRIMARY KEY, name VARCHAR, city VARCHAR, "
    "lat DOUBLE, lon DOUBLE)",
    "CREATE TABLE routes (route_id VARCHAR PRIMARY KEY, origin VARCHAR, dest VARCHAR, "
    "itinerary_count INTEGER, showcase BOOLEAN, hubs VARCHAR[], document_gz BLOB, "
    "document_bytes BIGINT, document_sha256 VARCHAR)",
    # Days that are in no document (specs/011 FR-009), as offsets in the period: scheduled to
    # connect but not counted, and reaching outside the data. Only itineraries that have some.
    "CREATE TABLE other_days (itinerary_id VARCHAR PRIMARY KEY, not_counted INTEGER[], "
    "outside INTEGER[])",
)

OtherDays = tuple[str, list[int], list[int]]


class DatabaseWriter:
    """Writes the database in batches: ``add`` route documents as they are built, then
    ``finish`` with the airports and the ``meta`` row. The file is written to a temporary
    name and moved into place only when finished."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._tmp = path.with_name(path.name + ".partial")
        self._tmp.parent.mkdir(parents=True, exist_ok=True)
        for p in (self._tmp, self._tmp.with_name(self._tmp.name + ".wal")):
            p.unlink(missing_ok=True)
        self._con = duckdb.connect(str(self._tmp))
        for sql in _TABLES:
            self._con.execute(sql)
        self.routes = 0
        self.document_bytes = 0
        self.largest: tuple[int, str] = (0, "")

    def add(self, docs: Iterable[RouteDoc]) -> None:
        rows = [
            (
                d.route_id,
                d.origin,
                d.dest,
                d.itinerary_count,
                d.showcase,
                list(d.hubs),
                d.document_gz,
                len(d.document),
                hashlib.sha256(d.document).hexdigest(),
            )
            for d in docs
        ]
        if rows:
            self._con.executemany("INSERT INTO routes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
        for r in rows:
            self.routes += 1
            self.document_bytes += r[7]
            self.largest = max(self.largest, (r[7], r[0]))

    def add_other_days(self, rows: Sequence[OtherDays]) -> None:
        if rows:
            self._con.executemany("INSERT INTO other_days VALUES (?, ?, ?)", list(rows))

    def finish(self, meta: ServeMeta, airports: Sequence[AirportInfo]) -> str:
        """Write the airports and meta, close, move into place; returns the content digest."""
        self._con.executemany(
            "INSERT INTO airports VALUES (?, ?, ?, ?, ?)",
            [
                (a.code, a.name, a.city, a.lat, a.lon)
                for a in sorted(airports, key=lambda a: a.code)
            ],
        )
        self._con.execute(
            "INSERT INTO meta VALUES (?, ?)", [meta.schema_version, meta.model_dump_json()]
        )
        self._con.execute("CHECKPOINT")
        self._con.close()
        self.path.unlink(missing_ok=True)
        self._tmp.replace(self.path)
        return content_digest(self.path)

    def abort(self) -> None:
        self._con.close()
        self._tmp.unlink(missing_ok=True)


def _open(path: Path) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(path), read_only=True)


def read_meta(path: Path) -> ServeMeta:
    con = _open(path)
    try:
        rows = con.execute("SELECT schema_version, document FROM meta").fetchall()
    finally:
        con.close()
    if len(rows) != 1:
        raise ValueError(f"{path}: meta must have exactly one row, found {len(rows)}")
    meta = ServeMeta.model_validate_json(rows[0][1])
    if meta.schema_version != SCHEMA_VERSION or rows[0][0] != SCHEMA_VERSION:
        raise ValueError(f"{path}: schema {meta.schema_version}, expected {SCHEMA_VERSION}")
    return meta


def content_digest(path: Path) -> str:
    """sha256 over the meta row (without the run's duration and time), the airports and each
    route's id and document digest, in key order: equal for equal contents."""
    con = _open(path)
    try:
        digest = hashlib.sha256()
        [(document,)] = con.execute("SELECT document FROM meta").fetchall()
        meta = json.loads(document)
        meta.pop("built_at", None)
        meta.get("measurements", {}).pop("duration_s", None)
        digest.update(json.dumps(meta, sort_keys=True).encode())
        for row in con.execute("SELECT * FROM airports ORDER BY code").fetchall():
            digest.update(repr(row).encode())
        for route_id, sha in con.execute(
            "SELECT route_id, document_sha256 FROM routes ORDER BY route_id"
        ).fetchall():
            digest.update(f"{route_id}:{sha}\n".encode())
        for row in con.execute("SELECT * FROM other_days ORDER BY itinerary_id").fetchall():
            digest.update(repr(row).encode())
        # The search tables (specs/007 data-model.md), in key order.
        tables = {
            str(t) for (t,) in con.execute("SELECT table_name FROM duckdb_tables()").fetchall()
        }
        for table, key in (
            ("flight_numbers", "airline, number"),
            ("flight_slots", "airline, number, slot_id"),
            ("search_itineraries", "itinerary_id"),
            ("flight_records", "airline, number, origin, dest"),
            ("hub_pools", "hub, band, time_of_day"),
            ("two_stop_trips", "itinerary_id"),
            ("two_stop_slots", "airline, number, slot_id"),
        ):
            digest.update(f"[{table}]\n".encode())
            if table in tables:
                for row in con.execute(f"SELECT * FROM {table} ORDER BY {key}").fetchall():
                    digest.update(repr(row).encode())
        return digest.hexdigest()
    finally:
        con.close()


def read_document(con: duckdb.DuckDBPyConnection, route_id: str) -> bytes | None:
    """The uncompressed response bytes for one route, or None."""
    row = con.execute("SELECT document_gz FROM routes WHERE route_id = ?", [route_id]).fetchone()
    return None if row is None else gzip.decompress(row[0])


def showcase_problems(route: RouteFile, published: RouteFile) -> list[str]:
    """FR-004 (revised in review round 1): every itinerary the showcase file publishes, its
    comparisons and its disruption notes are identical in the route's document, which may
    list more itineraries (and so more notes)."""
    out: list[str] = []
    if route.comparisons != published.comparisons:
        out.append(f"{route.route_id}: comparisons differ from the published file")
    notes = {n.note_id: n for n in route.disruption_notes}
    out += [
        f"{route.route_id}: disruption note {n.note_id} differs or is missing"
        for n in published.disruption_notes
        if notes.get(n.note_id) != n
    ]
    ours = {i.itinerary_id: i for i in route.itineraries}
    for it in published.itineraries:
        mine = ours.get(it.itinerary_id)
        if mine is None:
            out.append(f"{route.route_id}: {it.itinerary_id} is missing from the document")
        elif stable_bytes(mine) != stable_bytes(it):
            out.append(f"{route.route_id}: {it.itinerary_id} differs from the published file")
    return out


def validate_database(
    path: Path,
    showcase_dir: Path | None,
    context: Mapping[str, Any],
    *,
    only: Sequence[str] | None = None,
    search_sample: int | None = None,
) -> list[str]:
    """Every problem found: documents that are not valid ``ApiRoute``s for their row, a
    data version that differs from ``meta``, hubs or ends without airport data, counts that
    do not match, and showcase routes that break FR-004 against the committed files
    (``showcase_problems``). ``only`` limits the document checks to those routes (the API's startup
    check); showcase routes are always checked."""
    meta = read_meta(path)
    con = _open(path)
    problems: list[str] = []
    try:
        codes = {c for (c,) in con.execute("SELECT code FROM airports").fetchall()}
        rows = con.execute(
            "SELECT route_id, itinerary_count, showcase, hubs, document_sha256 FROM routes "
            "ORDER BY route_id"
        ).fetchall()
        showcase_ids = {r[0] for r in rows if r[2]}
        wanted = set(only) | showcase_ids if only is not None else None
        for route_id, count, showcase, hubs, sha in rows:
            origin, dest = route_id.split("-")
            missing = sorted({origin, dest, *hubs} - codes)
            if missing:
                problems.append(f"{route_id}: airports missing {missing}")
            if wanted is not None and route_id not in wanted:
                continue
            data = read_document(con, route_id)
            if data is None or hashlib.sha256(data).hexdigest() != sha:
                problems.append(f"{route_id}: document digest differs")
                continue
            try:
                api = ApiRoute.model_validate_json(data, context=dict(context))
            except ValueError as exc:
                problems.append(f"{route_id}: invalid document: {exc}")
                continue
            if api.route.route_id != route_id:
                problems.append(f"{route_id}: document is for {api.route.route_id}")
            if api.data_version != meta.data_version:
                problems.append(f"{route_id}: data version differs from meta")
            if len(api.route.itineraries) != count:
                problems.append(f"{route_id}: itinerary_count {count} differs from document")
            if showcase and showcase_dir is not None:
                committed = showcase_dir / "routes" / f"{route_id}.json"
                if not committed.exists():
                    problems.append(f"{route_id}: no committed showcase file")
                else:
                    problems += showcase_problems(
                        api.route, RouteFile.model_validate_json(committed.read_bytes())
                    )
        if showcase_dir is not None:
            committed_ids = {p.stem for p in (showcase_dir / "routes").glob("*.json")}
            if committed_ids != showcase_ids:
                problems.append(
                    f"showcase routes {sorted(showcase_ids)} differ from the committed "
                    f"{sorted(committed_ids)}"
                )
        # The API's startup check (``only``) compares just the routes it names; a full or
        # sampled validation also runs the table-wide checks.
        checked = [r[0] for r in rows if wanted is None or r[0] in wanted]
        problems += search_problems(
            con,
            meta,
            checked,
            showcase_ids,
            search_sample=search_sample,
            table_checks=only is None,
        )
        if only is None:
            from flight_pipeline.two_stop import table_problems

            problems += table_problems(con, meta)
    finally:
        con.close()
    return problems


def search_problems(
    con: duckdb.DuckDBPyConnection,
    meta: ServeMeta,
    route_ids: Sequence[str],
    showcase_ids: set[str],
    *,
    search_sample: int | None = None,
    table_checks: bool = True,
) -> list[str]:
    """The search tables' checks (specs/007 data-model.md "Validation additions"). Every
    route's itineraries are compared with their rows, or, with ``search_sample``, the
    showcase routes and every ``search_sample``-th route in id order."""
    from flight_pipeline.serve_search import (
        SEARCH_COLUMNS,
        SEARCH_TABLES,
        date_line_days,
        mask_count,
        other_days,
        period_days,
        search_row,
    )

    tables = {str(t) for (t,) in con.execute("SELECT table_name FROM duckdb_tables()").fetchall()}
    missing = [t for t in SEARCH_TABLES if t not in tables]
    if missing:
        return [f"search tables missing: {missing}"]
    out: list[str] = []
    n_days = period_days(meta.period)
    select = f"SELECT {', '.join(SEARCH_COLUMNS)} FROM search_itineraries"
    if table_checks:
        fetched = con.execute(select).fetchall()
    else:  # only the named routes' rows: the startup check stays small
        fetched = con.execute(f"{select} WHERE list_contains(?, route_id)", [list(route_ids)])
        fetched = fetched.fetchall()
    rows = {str(r[0]): r for r in fetched}
    others = other_days(con)
    seen = 0
    for k, route_id in enumerate(route_ids):
        if search_sample is not None and route_id not in showcase_ids and k % search_sample:
            continue
        data = read_document(con, route_id)
        if data is None:
            continue
        api = ApiRoute.model_validate_json(data)
        for it in api.route.itineraries:
            seen += 1
            row = rows.get(it.itinerary_id)
            if row is None:
                out.append(f"{it.itinerary_id}: no search row")
                continue
            other = others.get(it.itinerary_id, ([], []))
            crossed = date_line_days(route_id[:3], it.hub, api.airports)
            want = search_row(
                it, route_id, str(row[5]), str(row[6]), n_days, *other, date_line=crossed
            )
            got = dict(zip(SEARCH_COLUMNS, row, strict=True))
            got["paired_mask"] = bytes(got["paired_mask"])
            if got != want.__dict__:
                diff = sorted(c for c in SEARCH_COLUMNS if got[c] != want.__dict__[c])
                out.append(f"{it.itinerary_id}: search row differs from its document in {diff}")
    if not table_checks:
        return out
    if search_sample is None and seen != len(rows):
        out.append(f"search_itineraries has {len(rows)} rows for {seen} itineraries")
    slots = {str(r[5]) for r in rows.values()} | {str(r[6]) for r in rows.values()}
    numbers = {
        (str(a), int(n))
        for a, n in con.execute("SELECT airline, number FROM flight_numbers").fetchall()
    }
    for airline, number, slot_id, days, share, mask in con.execute(
        "SELECT airline, number, slot_id, days, share, day_mask FROM flight_slots"
    ).fetchall():
        name = f"{airline}{number} on {slot_id}"
        if str(slot_id) not in slots:
            out.append(f"{name}: slot used by no itinerary")
        if (str(airline), int(number)) not in numbers:
            out.append(f"{name}: not in flight_numbers")
        last = int.from_bytes(bytes(mask), "little").bit_length() - 1
        if mask_count(bytes(mask)) != days or last >= n_days:
            out.append(f"{name}: day_mask does not hold {days} days of the period")
        if not 0 < share <= 1:
            out.append(f"{name}: share {share} outside (0, 1]")
    for itinerary_id, paired, mask in con.execute(
        "SELECT itinerary_id, paired_days, paired_mask FROM search_itineraries"
    ).fetchall():
        if mask_count(bytes(mask)) != paired:
            out.append(f"{itinerary_id}: paired_mask does not hold {paired} days")
    # specs/008: each record's counts fit its days; each pool equals a recount of the rows.
    bad = con.execute(
        "SELECT airline, number, origin, dest FROM flight_records WHERE scheduled_days < 1 "
        "OR on_time + cancelled + diverted + excluded > scheduled_days OR origin = dest"
    ).fetchall()
    out += [f"{a}{n} {o}-{d}: flight record counts do not fit its days" for a, n, o, d in bad]
    # A leg flies at most once a day under one number (review round 3).
    longest = con.execute("SELECT max(scheduled_days) FROM flight_records").fetchone()
    if longest is not None and longest[0] is not None and int(longest[0]) > n_days:
        out.append(f"a flight record has {longest[0]} days in a period of {n_days}")
    # Every number in the data has records, and only those (review round 1).
    for label, sql in (
        (
            "in flight_numbers without a record",
            "SELECT airline, number FROM flight_numbers "
            "EXCEPT SELECT airline, number FROM flight_records",
        ),
        (
            "with a record but not in flight_numbers",
            "SELECT airline, number FROM flight_records "
            "EXCEPT SELECT airline, number FROM flight_numbers",
        ),
    ):
        missing_numbers = con.execute(sql).fetchall()
        if missing_numbers:
            out.append(f"{len(missing_numbers)} numbers {label}, e.g. {missing_numbers[0]}")
    # Each record's status and small sample, by the published minimum and floor.
    from flight_pipeline.fallbacks import flight_record

    params = meta.search
    if params is not None:
        for a, n, o, d, sched, on, c, dv, e, dep, arr in con.execute(
            "SELECT * FROM flight_records"
        ).fetchall():
            if sched < 1 or on + c + dv + e > sched or o == d:
                continue  # already reported above
            try:
                flight_record(
                    f"{a}{n}",
                    str(o),
                    str(d),
                    int(dep),
                    int(arr),
                    scheduled=int(sched),
                    on_time=int(on),
                    cancelled=int(c),
                    diverted=int(dv),
                    excluded=int(e),
                    params=params,
                )
            except ValueError as exc:
                out.append(f"{a}{n} {o}-{d}: {exc}")
    from flight_pipeline.fallbacks import pool_rows

    recount = pool_rows(
        (str(r[3]), int(r[11]), int(r[12]), int(r[16]), int(r[17])) for r in rows.values()
    )
    stored = [
        tuple(r)
        for r in con.execute(
            "SELECT hub, band, time_of_day, itineraries, paired_days, feasible FROM hub_pools "
            "ORDER BY hub, band, time_of_day"
        ).fetchall()
    ]
    if sorted(recount) != stored:
        out.append("hub_pools differ from a recount of search_itineraries")
    return out


def utc_now() -> str:
    return dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat()

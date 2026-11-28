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

from flight_pipeline.api_models import ApiRoute, DataVersion, route_airport_codes
from flight_pipeline.showcase.models import AirportInfo, Assumptions, DataPeriod, RouteFile
from flight_pipeline.showcase.publish import stable_bytes

SCHEMA_VERSION = "1.0.0"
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
)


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
    finally:
        con.close()
    return problems


def utc_now() -> str:
    return dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat()

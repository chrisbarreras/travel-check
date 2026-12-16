"""Read-only access to the API database (specs/006 data-model.md "Database file")."""

from __future__ import annotations

import gzip
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
from flight_pipeline.api_models import AirportList, CoveredAirport, CoveredRoute
from flight_pipeline.serve import ServeMeta, read_meta, validate_database
from flight_pipeline.serve_search import SEARCH_COLUMNS


class StoreError(RuntimeError):
    """The database is missing or failed its startup checks."""


@dataclass(frozen=True)
class FlightSlot:
    """One schedule slot a flight number used (specs/007 data-model.md ``flight_slots``)."""

    slot_id: str
    share: float
    day_mask: bytes


@dataclass
class Store:
    path: Path
    meta: ServeMeta
    _con: duckdb.DuckDBPyConnection
    _ids: frozenset[str]
    _hubs: list[str] | None = None

    @classmethod
    def open(cls, path: Path) -> Store:
        """Open read-only and check the showcase routes and the largest route (data-model.md
        "Validation"). Raises StoreError on any problem."""
        if not path.exists():
            raise StoreError(f"database {path} not found")
        try:
            meta = read_meta(path)
            largest = str(meta.measurements.get("largest_route", ""))
            problems = validate_database(path, None, {}, only=[largest] if largest else [])
        except (ValueError, duckdb.Error) as exc:
            raise StoreError(f"database {path} is not readable: {exc}") from exc
        if problems:
            raise StoreError("; ".join(problems))
        # One thread: a request is one lookup, and the free tier has a tenth of a CPU even
        # where the container reports the host's cores (review round 4).
        con = duckdb.connect(
            str(path), read_only=True, config={"memory_limit": "256MB", "threads": 1}
        )
        ids = frozenset(str(r) for (r,) in con.execute("SELECT route_id FROM routes").fetchall())
        return cls(path=path, meta=meta, _con=con, _ids=ids)

    def close(self) -> None:
        self._con.close()

    # --- Search (specs/007-route-search) ------------------------------------------------

    def airport_list(self) -> AirportList:
        """The covered airports with cities and their covered arrivals (research R8)."""
        cur = self._con.cursor()
        dests: dict[str, list[str]] = {}
        for origin, dest in cur.execute(
            "SELECT origin, dest FROM routes ORDER BY origin, dest"
        ).fetchall():
            dests.setdefault(str(origin), []).append(str(dest))
            dests.setdefault(str(dest), [])
        names = {
            str(c): (str(n), str(city))
            for c, n, city in cur.execute("SELECT code, name, city FROM airports").fetchall()
        }
        return AirportList(
            data_version=self.meta.data_version,
            period=self.meta.period,
            airports=[
                CoveredAirport(code=code, name=names[code][0], city=names[code][1], destinations=d)
                for code, d in sorted(dests.items())
            ],
        )

    def in_data(self, airline: str, number: int) -> bool:
        row = (
            self._con.cursor()
            .execute(
                "SELECT 1 FROM flight_numbers WHERE airline = ? AND number = ?", [airline, number]
            )
            .fetchone()
        )
        return row is not None

    def slots_for(self, airline: str, number: int) -> list[FlightSlot]:
        rows = (
            self._con.cursor()
            .execute(
                "SELECT slot_id, share, day_mask FROM flight_slots "
                "WHERE airline = ? AND number = ? ORDER BY slot_id",
                [airline, number],
            )
            .fetchall()
        )
        return [FlightSlot(str(s), float(sh), bytes(m)) for s, sh, m in rows]

    # --- Coverage fallbacks (specs/008-coverage-fallbacks) -------------------------------

    def records_for(self, airline: str, number: int) -> list[tuple[Any, ...]]:
        """(origin, dest, scheduled, on_time, cancelled, diverted, excluded, dep, arr) per leg."""
        return (
            self._con.cursor()
            .execute(
                "SELECT origin, dest, scheduled_days, on_time, cancelled, diverted, excluded, "
                "dep_local_min, arr_local_min FROM flight_records "
                "WHERE airline = ? AND number = ? ORDER BY dep_local_min, origin, dest",
                [airline, number],
            )
            .fetchall()
        )

    def pool_for(self, hub: str, band: str, time_of_day: str) -> tuple[int, int, int]:
        """(itineraries, paired days, feasible days) of a hub pool, zeros when there is none."""
        row = (
            self._con.cursor()
            .execute(
                "SELECT itineraries, paired_days, feasible FROM hub_pools "
                "WHERE hub = ? AND band = ? AND time_of_day = ?",
                [hub, band, time_of_day],
            )
            .fetchone()
        )
        return (0, 0, 0) if row is None else (int(row[0]), int(row[1]), int(row[2]))

    def analyzed_hubs(self) -> list[str]:
        if self._hubs is None:
            self._hubs = sorted(
                str(h)
                for (h,) in self._con.cursor()
                .execute("SELECT DISTINCT hub FROM search_itineraries")
                .fetchall()
            )
        return self._hubs

    def route_rows(
        self, route_id: str, limit: int | None = None, *, rated: bool = False
    ) -> tuple[list[dict[str, Any]], int]:
        """A route's search rows in feasibility order (at most ``limit``; with ``rated``,
        only those with enough days for a rate), and the count of all of them."""
        cur = self._con.cursor()
        rows = cur.execute(
            f"SELECT {', '.join(SEARCH_COLUMNS)} FROM search_itineraries WHERE route_id = ? "
            + ("AND rate IS NOT NULL " if rated else "")
            + "ORDER BY rate IS NULL, rate DESC, paired_days DESC, itinerary_id"
            + (f" LIMIT {int(limit)}" if limit is not None else ""),
            [route_id],
        ).fetchall()
        [(total,)] = cur.execute(
            "SELECT count(*) FROM search_itineraries WHERE route_id = ?", [route_id]
        ).fetchall()
        return [dict(zip(SEARCH_COLUMNS, r, strict=True)) for r in rows], int(total)

    def usual_numbers(self, slot_ids: list[str]) -> dict[str, tuple[str, int, float, bytes]]:
        """For each slot, the number it carried on the most days, with its share and mask."""
        if not slot_ids:
            return {}
        marks = ", ".join("?" * len(slot_ids))
        rows = (
            self._con.cursor()
            .execute(
                "SELECT slot_id, arg_max(airline, share), arg_max(number, share), max(share), "
                f"arg_max(day_mask, share) FROM flight_slots WHERE slot_id IN ({marks}) "
                "GROUP BY slot_id",
                slot_ids,
            )
            .fetchall()
        )
        return {str(s): (str(a), int(n), float(sh), bytes(m)) for s, a, n, sh, m in rows}

    def pair_hubs(self, origin: str, dest: str) -> tuple[list[str], list[str]]:
        """The hubs of covered routes from ``origin`` and to ``dest``."""
        cur = self._con.cursor()

        def hubs(column: str, code: str) -> list[str]:
            rows = cur.execute(
                f"SELECT DISTINCT unnest(hubs) FROM routes WHERE {column} = ?", [code]
            ).fetchall()
            return sorted(str(h) for (h,) in rows)

        return hubs("origin", origin), hubs("dest", dest)

    def itineraries_on(self, column: str, slot_ids: list[str]) -> list[dict[str, Any]]:
        """Search rows whose ``slot_in`` or ``slot_out`` is one of ``slot_ids``."""
        if column not in ("slot_in", "slot_out"):
            raise ValueError(column)
        if not slot_ids:
            return []
        marks = ", ".join("?" * len(slot_ids))
        rows = (
            self._con.cursor()
            .execute(
                f"SELECT {', '.join(SEARCH_COLUMNS)} FROM search_itineraries "
                f"WHERE {column} IN ({marks})",
                slot_ids,
            )
            .fetchall()
        )
        return [dict(zip(SEARCH_COLUMNS, r, strict=True)) for r in rows]

    def exists(self, route_id: str) -> bool:
        return route_id in self._ids

    def route_ids(self) -> list[str]:
        return sorted(self._ids)

    def covered_routes(self) -> list[CoveredRoute]:
        rows = (
            self._con.cursor()
            .execute(
                "SELECT route_id, origin, dest, itinerary_count, showcase FROM routes "
                "ORDER BY route_id"
            )
            .fetchall()
        )
        return [
            CoveredRoute(route_id=r, origin=o, dest=d, itinerary_count=n, showcase=s)
            for r, o, d, n, s in rows
        ]

    def entry(self, route_id: str) -> tuple[bytes, str] | None:
        """The stored, gzip-compressed response for one route and the sha256 of its
        uncompressed bytes (the ETag)."""
        if route_id not in self._ids:
            return None
        row = (
            self._con.cursor()
            .execute(
                "SELECT document_gz, document_sha256 FROM routes WHERE route_id = ?", [route_id]
            )
            .fetchone()
        )
        return None if row is None else (bytes(row[0]), str(row[1]))

    def document_gz(self, route_id: str) -> bytes | None:
        """The stored, gzip-compressed response for one route. A cursor per call: a DuckDB
        connection is not shared between threads."""
        if route_id not in self._ids:
            return None
        row = (
            self._con.cursor()
            .execute("SELECT document_gz FROM routes WHERE route_id = ?", [route_id])
            .fetchone()
        )
        return None if row is None else bytes(row[0])

    def document(self, route_id: str) -> bytes | None:
        gz = self.document_gz(route_id)
        return None if gz is None else gzip.decompress(gz)

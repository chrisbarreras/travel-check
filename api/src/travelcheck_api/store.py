"""Read-only access to the API database (specs/006 data-model.md "Database file")."""

from __future__ import annotations

import gzip
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
from flight_pipeline.api_models import AirportList, CoveredAirport, CoveredRoute, TripDay
from flight_pipeline.serve import ServeMeta, read_meta, validate_database
from flight_pipeline.serve_search import SEARCH_COLUMNS, mask_has

# What choosing and ranking itineraries needs, without their results.
KEY_COLUMNS = ("itinerary_id", "slot_in", "slot_out", "rate", "paired_days")


class StoreError(RuntimeError):
    """The database is missing or failed its startup checks."""


@dataclass(frozen=True)
class FlightSlot:
    """One schedule slot a flight number used (specs/007 data-model.md ``flight_slots``)."""

    slot_id: str
    share: float
    day_mask: bytes


@dataclass(frozen=True)
class TripMatch:
    """A two-stop trip that used three asked numbers: the share of each flight's days with its
    number and, for a day of the period, what is known of the trip and whether the numbers
    flew."""

    document: str
    shares: tuple[float, float, float]
    on_date: TripDay | None
    numbers: bool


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
            if meta.two_stop is None:
                problems.append("the database has no two-stop trips")
        except (ValueError, duckdb.Error) as exc:
            raise StoreError(f"database {path} is not readable: {exc}") from exc
        if problems:
            raise StoreError("; ".join(problems))
        # One thread: a request is one lookup, and the free tier has a tenth of a CPU even
        # where the container reports the host's cores (review round 4).
        # 128 MB of cache: with 256 MB the service peaked at 459 MB of the host's 512, and was
        # no faster (specs/011 D54).
        con = duckdb.connect(
            str(path), read_only=True, config={"memory_limit": "128MB", "threads": 1}
        )
        ids = frozenset(str(r) for (r,) in con.execute("SELECT route_id FROM routes").fetchall())
        return cls(path=path, meta=meta, _con=con, _ids=ids)

    def close(self) -> None:
        self._con.close()

    # --- Search (specs/007-route-search) ------------------------------------------------

    def airport_list(self) -> AirportList:
        """The covered airports with cities and their covered arrivals (research R8)."""
        rows = (
            self._con.cursor()
            .execute("SELECT origin, dest FROM routes ORDER BY origin, dest")
            .fetchall()
        )
        return self._airport_list([(str(o), str(d)) for o, d in rows])

    def _airport_list(self, pairs: list[tuple[str, str]]) -> AirportList:
        dests: dict[str, list[str]] = {}
        for origin, dest in pairs:
            dests.setdefault(origin, []).append(dest)
            dests.setdefault(dest, [])
        names = {
            str(c): (str(n), str(city))
            for c, n, city in self._con.cursor()
            .execute("SELECT code, name, city FROM airports")
            .fetchall()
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

    # --- Trips with two stops (specs/010-multi-stop) -------------------------------------

    def two_stop_airport_list(self) -> AirportList:
        """The airports of two-stop trips, with the arrivals each reaches with two stops."""
        rows = (
            self._con.cursor()
            .execute("SELECT DISTINCT route_id FROM two_stop_trips ORDER BY route_id")
            .fetchall()
        )
        pairs = [str(r).split("-") for (r,) in rows]
        return self._airport_list([(o, d) for o, d in pairs])

    def two_stop_route(self, route_id: str, limit: int) -> tuple[list[str], int]:
        """The documents of a pair's trips in feasibility order, and the count of them all."""
        cur = self._con.cursor()
        rows = cur.execute(
            "SELECT document FROM two_stop_trips WHERE route_id = ? "
            "ORDER BY rate IS NULL, rate DESC, paired_days DESC, itinerary_id LIMIT ?",
            [route_id, limit],
        ).fetchall()
        [(total,)] = cur.execute(
            "SELECT count(*) FROM two_stop_trips WHERE route_id = ?", [route_id]
        ).fetchall()
        return [str(d) for (d,) in rows], int(total)

    def two_stop_slots(self, airline: str, number: int) -> dict[str, FlightSlot]:
        rows = (
            self._con.cursor()
            .execute(
                "SELECT slot_id, share, day_mask FROM two_stop_slots "
                "WHERE airline = ? AND number = ?",
                [airline, number],
            )
            .fetchall()
        )
        return {str(s): FlightSlot(str(s), float(sh), bytes(m)) for s, sh, m in rows}

    def two_stop_trips(
        self, slots: list[dict[str, FlightSlot]], day: int | None
    ) -> list[TripMatch]:
        """The trips whose three flights are in ``slots``, in feasibility order. ``day`` is
        the first flight's day of the period."""
        if not all(slots):
            return []
        where = " AND ".join(
            f"slot{k} IN ({', '.join('?' * len(s))})" for k, s in enumerate(slots, 1)
        )
        rows = (
            self._con.cursor()
            .execute(
                "SELECT document, slot1, slot2, slot3, offset2, offset3, "
                "paired_mask, excluded_mask, open_mask "
                f"FROM two_stop_trips WHERE {where} "
                "ORDER BY rate IS NULL, rate DESC, paired_days DESC, itinerary_id",
                [s for group in slots for s in sorted(group)],
            )
            .fetchall()
        )
        n_days = (self.meta.period.end - self.meta.period.start).days + 1
        out: list[TripMatch] = []
        for document, s1, s2, s3, offset2, offset3, paired, excluded, open_days in rows:
            legs = (slots[0][s1], slots[1][s2], slots[2][s3])
            on_date: TripDay | None = None
            numbers = False
            if day is not None:
                if mask_has(bytes(paired), day):
                    on_date = "connected"
                elif mask_has(bytes(excluded), day):
                    on_date = "not_counted"
                elif mask_has(bytes(open_days), day):
                    on_date = "outside_data"
                else:
                    on_date = "not_connected"
                # A flight dated outside the period says nothing about its number.
                days = (day, day + int(offset2), day + int(offset3))
                numbers = all(
                    mask_has(s.day_mask, d)
                    for s, d in zip(legs, days, strict=True)
                    if 0 <= d < n_days
                )
            out.append(
                TripMatch(
                    document=str(document),
                    shares=(legs[0].share, legs[1].share, legs[2].share),
                    on_date=on_date,
                    numbers=numbers,
                )
            )
        return out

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

    def connecting_airports(self) -> list[str]:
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

    def keys_on(self, column: str, slot_ids: list[str]) -> list[dict[str, Any]]:
        """``itineraries_on`` with only the columns that choose and rank (``KEY_COLUMNS``):
        about a quarter of the time, for callers that show few of many rows (specs/011 D52)."""
        return self._rows_on(KEY_COLUMNS, column, slot_ids)

    def itineraries(self, ids: list[str]) -> list[dict[str, Any]]:
        """The search rows of these itineraries."""
        return self._rows_on(SEARCH_COLUMNS, "itinerary_id", ids)

    def itineraries_on(self, column: str, slot_ids: list[str]) -> list[dict[str, Any]]:
        """Search rows whose ``slot_in`` or ``slot_out`` is one of ``slot_ids``."""
        return self._rows_on(SEARCH_COLUMNS, column, slot_ids)

    def _rows_on(
        self, columns: tuple[str, ...], column: str, values: list[str]
    ) -> list[dict[str, Any]]:
        if column not in ("slot_in", "slot_out", "itinerary_id"):
            raise ValueError(column)
        if not values:
            return []
        marks = ", ".join("?" * len(values))
        rows = (
            self._con.cursor()
            .execute(
                f"SELECT {', '.join(columns)} FROM search_itineraries WHERE {column} IN ({marks})",
                values,
            )
            .fetchall()
        )
        return [dict(zip(columns, r, strict=True)) for r in rows]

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

"""Read-only access to the API database (specs/006 data-model.md "Database file")."""

from __future__ import annotations

import gzip
from dataclasses import dataclass
from pathlib import Path

import duckdb
from flight_pipeline.api_models import CoveredRoute
from flight_pipeline.serve import ServeMeta, read_meta, validate_database


class StoreError(RuntimeError):
    """The database is missing or failed its startup checks."""


@dataclass
class Store:
    path: Path
    meta: ServeMeta
    _con: duckdb.DuckDBPyConnection
    _ids: frozenset[str]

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

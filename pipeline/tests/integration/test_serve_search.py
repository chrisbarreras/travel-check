"""The search tables on the synthetic year (specs/007-route-search research R2-R4, T001, T008)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import duckdb
import pytest

from flight_pipeline.api_models import TwoStopTrip
from flight_pipeline.cli import main
from flight_pipeline.serve import (
    DATABASE_NAME,
    SCHEMA_VERSION,
    content_digest,
    read_meta,
    validate_database,
)
from flight_pipeline.serve_search import mask_has, mask_offsets


@pytest.fixture(scope="module")
def served(finished: Path) -> Path:
    config = finished / "config" / "phase1.toml"
    assert main(["serve", "--config", str(config)]) == 0
    return finished


def db(root: Path) -> Path:
    return root / "derived" / DATABASE_NAME


def parquet(root: Path, name: str) -> str:
    return str(root / "derived" / f"{name}.parquet")


def test_paired_mask_is_keyed_by_the_inbound_service_date(served: Path) -> None:
    """T001: ``daily.day_offset`` counts days from the period start to the inbound flight's
    service date, so ``paired_mask`` bit i is that itinerary's connection departing on day i.
    Paired days are the connecting days less those excluded for data quality."""
    meta = read_meta(db(served))
    start = meta.period.start
    con = duckdb.connect(str(db(served)), read_only=True)
    days = (
        duckdb.connect()
        .execute(
            "SELECT itinerary_id, service_date FROM read_parquet(?) "
            "WHERE match_status = 'connects'",
            [parquet(served, "itinerary_days")],
        )
        .fetchall()
    )
    masks = {
        str(i): bytes(m)
        for i, m in con.execute(
            "SELECT itinerary_id, paired_mask FROM search_itineraries"
        ).fetchall()
    }
    expected: dict[str, list[int]] = {}
    for iid, date in days:
        expected.setdefault(str(iid), []).append((date - start).days)
    checked = 0
    for iid, offsets in expected.items():
        if iid in masks:
            paired = mask_offsets(masks[iid])
            assert set(paired) <= set(offsets), iid
            checked += 1
    assert checked > 0


def test_tables_are_complete_and_valid(served: Path) -> None:
    path = db(served)
    meta = read_meta(path)
    con = duckdb.connect(str(path), read_only=True)
    built = (
        duckdb.connect()
        .execute("SELECT count(*) FROM read_parquet(?)", [parquet(served, "itineraries")])
        .fetchone()
    )
    assert built is not None
    assert meta.measurements["search_itineraries"] == built[0]
    numbers = (
        duckdb.connect()
        .execute(
            "SELECT count(*) FROM (SELECT DISTINCT marketing_airline, flight_number "
            "FROM read_parquet(?))",
            [parquet(served, "slots_days")],
        )
        .fetchone()
    )
    assert numbers is not None
    assert meta.measurements["search_flight_numbers"] == numbers[0]
    assert validate_database(path, None, {"min_sample": 30}) == []
    # A slot that flew a number on a day has that day in its mask.
    sample = (
        duckdb.connect()
        .execute(
            "SELECT slot_id, service_date, marketing_airline, flight_number FROM read_parquet(?) "
            "ORDER BY ALL LIMIT 200",
            [parquet(served, "slots_days")],
        )
        .fetchall()
    )
    for slot, date, airline, number in sample:
        row = con.execute(
            "SELECT day_mask FROM flight_slots WHERE airline = ? AND number = ? AND slot_id = ?",
            [airline, number, slot],
        ).fetchone()
        if row is not None:  # only slots of covered itineraries are indexed
            day = (date - meta.period.start).days
            assert isinstance(date, dt.date)
            assert mask_has(bytes(row[0]), day)


def test_serve_search_again_gives_the_same_contents(served: Path) -> None:
    config = served / "config" / "phase1.toml"
    before = content_digest(db(served))
    assert main(["serve-search", "--config", str(config)]) == 0
    assert content_digest(db(served)) == before
    # publish_data reads the manifest: it describes the file as it now is.
    import json

    manifest = json.loads((served / "derived" / "serve_manifest.json").read_text("utf-8"))
    assert manifest["content_sha256"] == before
    assert manifest["schema_version"] == SCHEMA_VERSION
    assert len(manifest["inputs"]["sold_two_stop.parquet"]) == 64
    assert manifest["measurements"]["search_itineraries"] > 0
    assert main(["serve-search", "--config", str(config), "--validate"]) == 0
    assert main(["serve-search", "--config", str(config), "--validate", "--sample", "3"]) == 0


def test_the_sold_two_stop_trip_is_covered(served: Path) -> None:
    """specs/010: from the ticket files to the database. Every failure is at the first stop:
    the flights after it are never late enough to matter (synthetic.py)."""
    con = duckdb.connect(str(db(served)), read_only=True)
    [(document,)] = con.execute("SELECT document FROM two_stop_trips").fetchall()
    trip = TwoStopTrip.model_validate_json(document)
    assert [leg.origin for leg in trip.legs] == ["CMH", "ATL", "BOS"]
    assert trip.route_id == "CMH-ICT"
    assert trip.sold_passengers == 20  # 5 in each of the four quarters
    assert trip.paired_days == 365
    assert trip.connections[0].failed_here > 0
    assert trip.connections[1].failed_here == 0
    assert trip.count_worked == trip.connections[0].count_feasible
    assert read_meta(db(served)).measurements["two_stop_trips"] == 1


def test_flight_records_equal_a_recount(served: Path) -> None:
    """specs/008 SC-002: each flight record equals a recount of the on-time data."""
    con = duckdb.connect(str(db(served)), read_only=True)
    stored = {
        (a, n, o, d): (s, ot, c, dv, e)
        for a, n, o, d, s, ot, c, dv, e, *_ in con.execute(
            "SELECT * FROM flight_records"
        ).fetchall()
    }
    recount = (
        duckdb.connect()
        .execute(
            """
        SELECT marketing_airline, flight_number, origin, dest, count(*),
               count(*) FILTER (WHERE NOT cancelled AND NOT diverted
                   AND actual_arr_utc IS NOT NULL
                   AND date_diff('minute', sched_arr_utc, actual_arr_utc) < 15),
               count(*) FILTER (WHERE cancelled),
               count(*) FILTER (WHERE diverted AND NOT cancelled),
               count(*) FILTER (WHERE NOT cancelled AND NOT diverted AND actual_arr_utc IS NULL)
        FROM read_parquet(?) GROUP BY ALL
        """,
            [parquet(served, "flights")],
        )
        .fetchall()
    )
    assert len(recount) == len(stored)
    for a, n, o, d, *counts in recount:
        assert stored[(a, n, o, d)] == tuple(counts), (a, n, o, d)

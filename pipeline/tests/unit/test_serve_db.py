"""The API database writer and validator (specs/006-risk-api data-model.md, FR-003, FR-004)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import duckdb
import pytest

from flight_pipeline import serve_search, two_stop
from flight_pipeline.api_models import ApiRoute, DataVersion, TwoStopParameters
from flight_pipeline.serve import (
    SCHEMA_VERSION,
    DatabaseWriter,
    ServeMeta,
    content_digest,
    read_document,
    read_meta,
    route_doc,
    validate_database,
)
from flight_pipeline.serve_search import source_from_routes
from flight_pipeline.showcase.models import AirportInfo, DataPeriod, RouteFile, ShowcaseIndex
from flight_pipeline.showcase.publish import stable_bytes

REPO = Path(__file__).resolve().parents[3]
SHOWCASE = REPO / "shared" / "test-cases" / "showcase"
CONTEXT = {"min_sample": 30}


def index() -> ShowcaseIndex:
    return ShowcaseIndex.model_validate_json((SHOWCASE / "index.json").read_bytes())


def version() -> DataVersion:
    m = json.loads((SHOWCASE / "manifest.json").read_text(encoding="utf-8"))
    return DataVersion(
        code_version=m["code_version"],
        git_commit=m["git_commit"],
        config_sha256=m["config_sha256"],
        notes_sha256=m["notes_sha256"],
    )


def routes() -> list[RouteFile]:
    return [
        RouteFile.model_validate_json(p.read_bytes())
        for p in sorted((SHOWCASE / "routes").glob("*.json"))
    ]


def meta(**measurements: object) -> ServeMeta:
    return ServeMeta(
        schema_version=SCHEMA_VERSION,
        data_version=version(),
        built_at="2026-11-28T00:00:00+00:00",
        period=index().period,
        assumptions=index().assumptions,
        measurements={"routes": 12, "duration_s": 1.0, **measurements},
    )


def without_two_stop_trips(path: Path, source: duckdb.DuckDBPyConnection) -> None:
    """The two-stop step (specs/010) with no trips: the route files have none."""
    params = TwoStopParameters(
        min_sold_passengers=10,
        recurrence_threshold=0.6,
        min_sample_days=30,
        month_min_days=20,
        boarding_cutoff_min=15,
    )
    two_stop.add_to_database(path, source, [], params, [])


def build(path: Path, *, built_at: str = "2026-11-28T00:00:00+00:00", search: bool = True) -> str:
    airports = {a.code: a for a in index().airports}
    writer = DatabaseWriter(path)
    docs = [route_doc(r, airports, version(), showcase=True) for r in routes()]
    writer.add(docs[:5])
    writer.add(docs[5:])
    m = meta().model_copy(update={"built_at": built_at})
    digest = writer.finish(m, list(airports.values()))
    if not search:
        return digest
    source = duckdb.connect()
    source_from_routes(source, routes(), index().period)
    serve_search.build(path, source)
    without_two_stop_trips(path, source)
    source.close()
    return content_digest(path)


def test_showcase_database_is_valid_and_matches_committed_files(tmp_path: Path) -> None:
    db = tmp_path / "travelcheck.duckdb"
    build(db)
    assert validate_database(db, SHOWCASE, CONTEXT) == []
    assert read_meta(db).data_version == version()


def test_documents_round_trip_as_api_routes(tmp_path: Path) -> None:
    import duckdb

    db = tmp_path / "travelcheck.duckdb"
    build(db)
    con = duckdb.connect(str(db), read_only=True)
    try:
        data = read_document(con, "LIT-LGA")
        assert read_document(con, "XXX-YYY") is None
    finally:
        con.close()
    assert data is not None
    api = ApiRoute.model_validate_json(data)
    assert stable_bytes(api.route) == (SHOWCASE / "routes" / "LIT-LGA.json").read_bytes()
    assert [a.code for a in api.airports] == sorted(
        {"LIT", "LGA"} | {i.hub for i in api.route.itineraries}
    )


def test_content_digest_is_reproducible_and_ignores_run_time(tmp_path: Path) -> None:
    a = build(tmp_path / "a.duckdb")
    b = build(tmp_path / "b.duckdb", built_at="2030-01-01T00:00:00+00:00")
    assert a == b == content_digest(tmp_path / "a.duckdb")


def test_tampered_showcase_file_is_reported(tmp_path: Path) -> None:
    db = tmp_path / "travelcheck.duckdb"
    build(db)
    copy = tmp_path / "showcase"
    shutil.copytree(SHOWCASE, copy)
    target = copy / "routes" / "LIT-LGA.json"
    target.write_bytes(target.read_bytes().replace(b'"hub":"ATL"', b'"hub":"ORD"', 1))
    problems = validate_database(db, copy, CONTEXT)
    assert len(problems) == 1
    assert problems[0].startswith("LIT-LGA: LIT-ATL-LGA:")
    assert problems[0].endswith("differs from the published file")


def test_missing_committed_showcase_route_is_reported(tmp_path: Path) -> None:
    db = tmp_path / "travelcheck.duckdb"
    build(db)
    copy = tmp_path / "showcase"
    shutil.copytree(SHOWCASE, copy)
    (copy / "routes" / "LIT-LGA.json").unlink()
    problems = validate_database(db, copy, CONTEXT)
    assert "LIT-LGA: no committed showcase file" in problems


def test_route_without_airport_data_is_refused() -> None:
    route = routes()[0]
    with pytest.raises(ValueError, match="no airport data"):
        route_doc(route, {}, version(), showcase=False)


def test_unfinished_writer_leaves_no_database(tmp_path: Path) -> None:
    db = tmp_path / "travelcheck.duckdb"
    writer = DatabaseWriter(db)
    writer.abort()
    assert not db.exists()
    assert not list(tmp_path.glob("*.partial"))


def test_writer_records_counts_and_largest_route(tmp_path: Path) -> None:
    airports = {a.code: a for a in index().airports}
    writer = DatabaseWriter(tmp_path / "x.duckdb")
    docs = [route_doc(r, airports, version(), showcase=True) for r in routes()]
    writer.add(docs)
    largest = max(docs, key=lambda d: (len(d.document), d.route_id))
    assert writer.routes == 12
    assert writer.document_bytes == sum(len(d.document) for d in docs)
    assert writer.largest == (len(largest.document), largest.route_id)
    writer.finish(meta(), list(airports.values()))


def test_period_type_is_the_phase1_period() -> None:
    assert ServeMeta.model_fields["period"].annotation is DataPeriod
    assert AirportInfo.model_fields["code"] is not None


def test_build_inputs_changed_compares_with_git(tmp_path: Path) -> None:
    """serve accepts showcase files published at an earlier commit only when no pipeline
    code or configuration changed since (review round 1). A throwaway repository, so the
    test does not depend on this checkout's history or depth (review round 3)."""
    import subprocess

    from flight_pipeline.serve_stage import build_inputs_changed

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()

    git("init", "-q")
    (tmp_path / "pipeline" / "src").mkdir(parents=True)
    (tmp_path / "config").mkdir()
    (tmp_path / "pipeline" / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "config" / "c.toml").write_text("a = 1\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "first")
    first = git("rev-parse", "HEAD")
    (tmp_path / "web.txt").write_text("not a build input\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "docs only")
    assert build_inputs_changed(tmp_path, first) is False
    (tmp_path / "pipeline" / "src" / "a.py").write_text("x = 2\n", encoding="utf-8")
    git("commit", "-q", "-am", "code")
    assert build_inputs_changed(tmp_path, first) is True
    assert build_inputs_changed(tmp_path, "unknown") is True  # inside git, not trusted


def test_a_showcase_document_may_list_more_itineraries(tmp_path: Path) -> None:
    """FR-004 as revised: a file shows at most 12 of a route's itineraries (review round 2)."""
    airports = {a.code: a for a in index().airports}
    docs = []
    for r in routes():
        if r.route_id == "LIT-LGA":
            extra = r.itineraries[0].model_copy(
                update={"itinerary_id": "LIT-ATL-LGA:EXTRA", "faster_alternatives": []}
            )
            r = r.model_copy(update={"itineraries": [*r.itineraries, extra]})
        docs.append(route_doc(r, airports, version(), showcase=True))
    db = tmp_path / "wide.duckdb"
    writer = DatabaseWriter(db)
    writer.add(docs)
    writer.finish(meta(), list(airports.values()))
    source = duckdb.connect()
    documented = [
        RouteFile.model_validate_json(
            ApiRoute.model_validate_json(d.document).route.model_dump_json()
        )
        for d in docs
    ]
    source_from_routes(source, documented, index().period)
    serve_search.build(db, source)
    without_two_stop_trips(db, source)
    assert validate_database(db, SHOWCASE, CONTEXT) == []


# --- Search tables (specs/007-route-search data-model.md "Validation additions") ---------


def test_search_tables_are_built_and_counted(tmp_path: Path) -> None:
    db = tmp_path / "travelcheck.duckdb"
    build(db)
    m = read_meta(db)
    n = sum(len(r.itineraries) for r in routes())
    assert m.schema_version == SCHEMA_VERSION
    assert m.measurements["search_itineraries"] == n
    assert m.measurements["search_flight_slots"] > 0
    assert m.data_version == version()


def test_missing_search_tables_are_reported(tmp_path: Path) -> None:
    db = tmp_path / "travelcheck.duckdb"
    build(db, search=False)
    assert any("search tables missing" in p for p in validate_database(db, SHOWCASE, CONTEXT))


def test_rebuilding_the_search_tables_keeps_the_digest(tmp_path: Path) -> None:
    db = tmp_path / "travelcheck.duckdb"
    first = build(db)
    source = duckdb.connect()
    source_from_routes(source, routes(), index().period)
    serve_search.build(db, source)
    assert content_digest(db) == first
    con = duckdb.connect(str(db))
    con.execute(
        "UPDATE flight_slots SET share = share / 2 WHERE slot_id = ("
        "SELECT min(slot_id) FROM flight_slots)"
    )
    con.close()
    assert content_digest(db) != first


@pytest.mark.parametrize(
    ("sql", "message"),
    [
        (
            "UPDATE search_itineraries SET hub = 'XXX' WHERE itinerary_id = ("
            "SELECT min(itinerary_id) FROM search_itineraries)",
            "differs from its document",
        ),
        (
            "UPDATE search_itineraries SET paired_days = paired_days + 1 WHERE itinerary_id = ("
            "SELECT min(itinerary_id) FROM search_itineraries)",
            "differs from its document",
        ),
        (
            "DELETE FROM search_itineraries WHERE itinerary_id = ("
            "SELECT min(itinerary_id) FROM search_itineraries)",
            "no search row",
        ),
        (
            "UPDATE flight_slots SET days = days + 1 WHERE slot_id = ("
            "SELECT min(slot_id) FROM flight_slots)",
            "day_mask",
        ),
        (
            "UPDATE flight_slots SET slot_id = 'NOPE' WHERE slot_id = ("
            "SELECT min(slot_id) FROM flight_slots)",
            "used by no itinerary",
        ),
        ("DELETE FROM flight_numbers", "not in flight_numbers"),
    ],
)
def test_tampered_search_tables_are_reported(tmp_path: Path, sql: str, message: str) -> None:
    db = tmp_path / "travelcheck.duckdb"
    build(db)
    con = duckdb.connect(str(db))
    con.execute(sql)
    con.close()
    problems = validate_database(db, SHOWCASE, CONTEXT)
    assert any(message in p for p in problems), problems


# --- Flight records and hub pools (specs/008-coverage-fallbacks) -------------------------


def test_flight_records_and_hub_pools_are_built(tmp_path: Path) -> None:
    db = tmp_path / "travelcheck.duckdb"
    build(db)
    m = read_meta(db)
    assert m.search is not None
    assert m.search.small_sample_floor == 5
    con = duckdb.connect(str(db), read_only=True)
    records = con.execute(
        "SELECT scheduled_days, on_time, cancelled, diverted, excluded FROM flight_records"
    ).fetchall()
    assert records
    assert m.measurements["search_flight_records"] == len(records)
    # Synthetic flights arrive 30 minutes late on every fifth day of the year.
    assert all(c == d == e == 0 for _, _, c, d, e in records)
    assert any(on < days for days, on, *_ in records)
    pools = con.execute("SELECT itineraries, paired_days, feasible FROM hub_pools").fetchall()
    assert pools
    assert all(f <= p for _, p, f in pools)
    con.close()


def test_tampered_hub_pool_is_reported(tmp_path: Path) -> None:
    db = tmp_path / "travelcheck.duckdb"
    build(db)
    con = duckdb.connect(str(db))
    con.execute(
        "UPDATE hub_pools SET feasible = feasible + 1 WHERE hub = (SELECT min(hub) FROM hub_pools)"
    )
    con.close()
    assert any("hub_pools" in p for p in validate_database(db, SHOWCASE, CONTEXT))

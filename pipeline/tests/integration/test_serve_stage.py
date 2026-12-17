"""The serve stage on the synthetic year (specs/006-risk-api User Story 2, FR-001 to FR-004)."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import duckdb
import pytest

from flight_pipeline.api_models import ApiRoute
from flight_pipeline.cli import main
from flight_pipeline.serve import DATABASE_NAME, content_digest, read_document, read_meta
from flight_pipeline.serve_stage import other_days_of, plan_batches
from flight_pipeline.showcase.models import RouteFile
from flight_pipeline.showcase.publish import stable_bytes


@pytest.fixture(scope="module")
def served(finished: Path) -> Path:
    config = finished / "config" / "phase1.toml"
    assert main(["serve", "--config", str(config)]) == 0
    return finished


def documents(root: Path) -> dict[str, ApiRoute]:
    db = root / "derived" / DATABASE_NAME
    con = duckdb.connect(str(db), read_only=True)
    try:
        ids = [str(r) for (r,) in con.execute("SELECT route_id FROM routes").fetchall()]
        out: dict[str, ApiRoute] = {}
        for route_id in ids:
            data = read_document(con, route_id)
            assert data is not None
            out[route_id] = ApiRoute.model_validate_json(data)
        return out
    finally:
        con.close()


def test_plan_batches_covers_every_origin_once() -> None:
    batches = plan_batches(["LIT", "ATL", "SFO", "ATL", "BOS"], 2)
    assert batches == [["ATL", "BOS"], ["LIT", "SFO"]]
    assert plan_batches([], 3) == []
    with pytest.raises(ValueError, match="at least 1"):
        plan_batches(["A"], 0)


def test_other_days_tells_the_kinds_apart() -> None:
    con = duckdb.connect()
    con.execute(
        "CREATE TABLE d AS SELECT 'X' AS itinerary_id, DATE '2025-11-01' + k AS service_date, "
        "slack AS status, match AS match_status FROM (VALUES "
        "(0, 'end_of_period', 'end_of_period'), (1, 'paired', 'connects'), "
        "(2, 'quality', 'connects'), (3, 'quality', 'not_connecting'), "
        "(4, 'not_connecting', 'not_connecting'), (9, 'end_of_period', 'end_of_period')"
        ") t(k, slack, match) UNION ALL "
        "SELECT 'Y', DATE '2025-11-01', 'paired', 'connects'"
    )
    got = other_days_of(con, "(SELECT * EXCLUDE (match_status) FROM d)", "d", dt.date(2025, 11, 1))
    assert got == [("X", [2], [0, 9])]


def test_every_built_itinerary_is_served_once(served: Path) -> None:
    con = duckdb.connect()
    built = {
        str(i)
        for (i,) in con.execute(
            "SELECT itinerary_id FROM read_parquet(?)",
            [str(served / "derived" / "itineraries.parquet")],
        ).fetchall()
    }
    docs = documents(served)
    seen = [i.itinerary_id for d in docs.values() for i in d.route.itineraries]
    assert len(seen) == len(set(seen))
    assert set(seen) == built
    for route_id, doc in docs.items():
        assert {f"{route_id.split('-')[0]}"} <= {a.code for a in doc.airports}


def test_thin_itineraries_carry_counts_and_no_rate(served: Path) -> None:
    for doc in documents(served).values():
        for it in doc.route.itineraries:
            if it.result.status == "insufficient_data":
                assert it.result.rate is None
                assert it.result.paired_days < 30
                assert not it.faster_alternatives


def test_days_that_are_not_counted_are_kept_apart(served: Path) -> None:
    """specs/011 FR-009: scheduled but not counted, and reaching outside the data. Both agree
    with the documents' own counts of left-out days, and neither is ever a counted day."""
    con = duckdb.connect(str(served / "derived" / DATABASE_NAME), read_only=True)
    rows = con.execute(
        "SELECT itinerary_id, not_counted, outside FROM search_itineraries"
    ).fetchall()
    con.close()
    its = {i.itinerary_id: i for d in documents(served).values() for i in d.route.itineraries}
    assert {r[0] for r in rows} == set(its)
    for itinerary_id, not_counted, outside in rows:
        it = its[itinerary_id]
        assert len(outside) == it.excluded_days.end_of_period
        assert len(not_counted) <= it.excluded_days.quality
        assert not set(it.daily.day_offset) & set(not_counted + outside)
        assert not set(not_counted) & set(outside)
    assert {tuple(r[1]) for r in rows if r[1]} == {(100, 102)}  # synthetic.NO_TIMES, BAD_CLOCK


def test_showcase_routes_match_the_published_files(served: Path) -> None:
    docs = documents(served)
    published = {
        p.stem: RouteFile.model_validate_json(p.read_bytes())
        for p in (served / "site-data" / "showcase" / "routes").glob("*.json")
    }
    assert published, "the synthetic run publishes showcase routes"
    for route_id, route in published.items():
        doc = docs[route_id].route
        ours = {i.itinerary_id: i for i in doc.itineraries}
        for it in route.itineraries:
            assert stable_bytes(ours[it.itinerary_id]) == stable_bytes(it)
        assert doc.comparisons == route.comparisons
    for route_id, doc in docs.items():
        if route_id not in published:
            assert doc.route.comparisons == []


def test_meta_and_manifest_record_the_measurements(served: Path) -> None:
    db = served / "derived" / DATABASE_NAME
    meta = read_meta(db)
    m = meta.measurements
    docs = documents(served)
    assert m["routes"] == len(docs)
    assert m["itineraries"] == sum(len(d.route.itineraries) for d in docs.values())
    assert m["largest_route"] in docs
    assert m["duration_s"] >= 0
    manifest = json.loads((served / "derived" / "serve_manifest.json").read_text("utf-8"))
    assert manifest["database_bytes"] == db.stat().st_size
    assert manifest["content_sha256"] == content_digest(db)
    assert set(manifest["inputs"]) >= {"flights.parquet", "itineraries.parquet", "slots.parquet"}
    assert all(len(v) == 64 for v in manifest["inputs"].values())
    assert manifest["sources"]  # the pinned source files, as in the showcase manifest
    published = json.loads((served / "site-data" / "showcase" / "manifest.json").read_text("utf-8"))
    assert meta.data_version.config_sha256 == published["config_sha256"]


def test_check_reproduces_the_database(served: Path) -> None:
    config = served / "config" / "phase1.toml"
    manifest = served / "derived" / "serve_manifest.json"
    before = manifest.read_bytes()
    assert main(["serve", "--check", "--config", str(config)]) == 0
    assert manifest.read_bytes() == before  # the check leaves the real manifest alone


def test_serve_refuses_showcase_files_from_another_configuration(
    served: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = served / "config" / "phase1.toml"
    changed = tmp_path / "config" / "phase1.toml"
    changed.parent.mkdir()
    text = config.read_text(encoding="utf-8").replace("batch_origins = 8", "batch_origins = 3")
    text = text.replace("\n[serve]", "\n# changed\n[serve]")
    changed.write_text(text, encoding="utf-8")
    (tmp_path / "config" / "disruption_notes.toml").write_bytes(
        (config.parent / "disruption_notes.toml").read_bytes()
    )
    assert main(["serve", "--config", str(changed)]) == 1
    assert "publish" in capsys.readouterr().err


def test_batches_do_not_change_the_database(served: Path, tmp_path: Path) -> None:
    """The full run uses 32 batches; one origin per batch must give the same contents as
    one batch for all (review round 4)."""
    from flight_pipeline.config import load_config
    from flight_pipeline.serve_stage import stage_serve
    from flight_pipeline.storage import connect

    config = served / "config" / "phase1.toml"
    cfg = load_config(config)
    one_each = cfg.model_copy(update={"serve": cfg.serve.model_copy(update={"batch_origins": 1})})
    db = tmp_path / "batched.duckdb"
    stage_serve(connect(), one_each, config, database=db)

    # The measurements name the batching itself; every route's document must be the same.
    def documents_and_airports(
        path: Path,
    ) -> tuple[list[tuple[object, ...]], list[tuple[object, ...]]]:
        con = duckdb.connect(str(path), read_only=True)
        try:
            docs = con.execute(
                "SELECT route_id, document_sha256 FROM routes ORDER BY route_id"
            ).fetchall()
            airports = con.execute("SELECT * FROM airports ORDER BY code").fetchall()
            return docs, airports
        finally:
            con.close()

    assert documents_and_airports(db) == documents_and_airports(served / "derived" / DATABASE_NAME)
    assert read_meta(db).measurements["batches"] > 1

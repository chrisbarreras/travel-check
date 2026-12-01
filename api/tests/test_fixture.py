"""The fixture database is reproducible (specs/006 research R10)."""

from pathlib import Path

from tests.fixtures.build_fixture import build


def test_fixture_rebuild_has_the_same_contents(fixture_db: Path, tmp_path: Path) -> None:
    from flight_pipeline.serve import content_digest

    assert build(tmp_path / "again.duckdb") == content_digest(fixture_db)

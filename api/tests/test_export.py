"""The web's API fixture files are current (specs/006 research R10)."""

from pathlib import Path

from tests.fixtures.export_json import OUT, exports


def test_web_fixture_files_are_current(fixture_db: Path) -> None:
    for name, data in exports(fixture_db).items():
        path = OUT / name
        assert path.exists(), f"{name}: run `uv run python -m tests.fixtures.export_json`"
        assert path.read_bytes() == data, f"{name} is stale"

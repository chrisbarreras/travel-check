"""Shared API test setup: the fixture database, built once per session from public data."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.fixtures.build_fixture import build


@pytest.fixture(scope="session")
def fixture_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("db") / "travelcheck.duckdb"
    build(path)
    return path


@pytest.fixture
def client(fixture_db: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    from travelcheck_api.app import create_app
    from travelcheck_api.settings import Settings

    app = create_app(Settings(database=fixture_db))
    with TestClient(app) as c:
        yield c

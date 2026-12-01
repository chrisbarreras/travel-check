"""Health, the data-version header and error bodies (contracts/api.md)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from flight_pipeline.api_models import ApiError, Health


def test_health_reports_ok_and_version(client: TestClient) -> None:
    r = client.get("/v1/health")
    assert r.status_code == 200
    health = Health.model_validate(r.json())
    assert r.headers["x-data-version"] == health.data_version.header()
    assert r.headers["cache-control"] == "no-store"


def test_health_is_503_when_the_database_fails_its_checks(tmp_path: Path) -> None:
    from travelcheck_api.app import create_app
    from travelcheck_api.settings import Settings

    app = create_app(Settings(database=tmp_path / "missing.duckdb"))
    with TestClient(app) as c:
        r = c.get("/v1/health")
    assert r.status_code == 503
    assert ApiError.model_validate(r.json()).error == "starting"


def test_unknown_path_is_an_api_error(client: TestClient) -> None:
    r = client.get("/v1/nothing")
    assert r.status_code == 404
    assert ApiError.model_validate(r.json()).error == "not_found"


def test_other_methods_are_405(client: TestClient) -> None:
    r = client.post("/v1/health")
    assert r.status_code == 405
    assert ApiError.model_validate(r.json()).error == "bad_request"

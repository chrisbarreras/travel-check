"""The post-deploy smoke check, against the fixture app (specs/006 FR-021)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from flight_pipeline.api_models import DataVersion
from scripts.smoke import SmokeError, expected_version, run, wait_until_up


def version(client: TestClient) -> DataVersion:
    return DataVersion.model_validate(client.get("/v1/health").json()["data_version"])


def test_smoke_passes_on_a_healthy_service(client: TestClient) -> None:
    lines = run(client, version(client))
    assert lines[0].startswith("health ok")
    assert any("/v1/routes/COS-LGA" in line for line in lines)  # the first showcase route
    # health, the list, a showcase route, one outside it, airports and two lookups
    # and the coverage of the reverse pair (specs/008), and the two-stop airports, a pair
    # and a lookup (specs/010)
    assert len(lines) == 11
    assert any("found in" in line for line in lines)
    assert any("not in the data" in line for line in lines)


def test_smoke_waits_for_the_expected_data_version(client: TestClient) -> None:
    other = version(client).model_copy(update={"notes_sha256": "c" * 64})
    t = [0.0]

    def sleep(s: float) -> None:
        t[0] += s

    with pytest.raises(SmokeError, match="data version"):
        run(client, other, limit_s=60, pause_s=10, clock=lambda: t[0], sleep=sleep)
    assert t[0] > 60


def test_waits_then_gives_up(tmp_path: Path) -> None:
    from travelcheck_api.app import create_app
    from travelcheck_api.settings import Settings

    t = [0.0]

    def sleep(s: float) -> None:
        t[0] += s

    with (
        TestClient(create_app(Settings(database=tmp_path / "none.duckdb"))) as c,
        pytest.raises(SmokeError, match="healthy"),
    ):
        wait_until_up(c, limit_s=30, pause_s=5, clock=lambda: t[0], sleep=sleep)
    assert t[0] > 30


def test_expected_version_reads_the_lock(tmp_path: Path) -> None:
    lock = tmp_path / "data.lock.json"
    v = {
        "code_version": "0.1.0",
        "git_commit": "abc123",
        "config_sha256": "a" * 64,
        "notes_sha256": "b" * 64,
    }
    lock.write_text(json.dumps({"data_version": v}), encoding="utf-8")
    assert expected_version(lock) == DataVersion.model_validate(v)


def test_smoke_waits_for_the_new_image(client: TestClient) -> None:
    """The previous image answers until the new one is up (review round 1)."""
    t = [0.0]

    def sleep(s: float) -> None:
        t[0] += s

    with pytest.raises(SmokeError, match="from commit"):
        run(
            client,
            version(client),
            "f" * 40,
            limit_s=30,
            pause_s=10,
            clock=lambda: t[0],
            sleep=sleep,
        )
    assert run(client, version(client), "unknown")[0].startswith("health ok")

"""The committed API database lock names the build of the committed static files (FR-012;
review round 4): the explorer accepts API data only when the versions are equal, so a
mismatch here would make every route outside the showcase "unavailable" in production."""

import json

import pytest

from tests.fixtures.build_fixture import REPO

LOCK = REPO / "api" / "data.lock.json"
MANIFEST = REPO / "site-data" / "showcase" / "manifest.json"


def test_lock_and_published_manifest_name_the_same_build() -> None:
    if not LOCK.exists():
        pytest.skip("no API database published yet")
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert lock["data_version"] == {
        "code_version": m["code_version"],
        "git_commit": m["git_commit"],
        "config_sha256": m["config_sha256"],
        "notes_sha256": m["notes_sha256"],
    }, "republish the API database (publish_data.py) with the static files"

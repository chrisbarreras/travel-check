"""The lock file's shape and the release tag (specs/006 FR-020)."""

from scripts.publish_data import data_repo_is_private, lock_document, release_tag

VERSION = {
    "code_version": "0.1.0",
    "git_commit": "abc123",
    "config_sha256": "a" * 64,
    "notes_sha256": "b" * 64,
}


def test_release_tag_names_the_data_version() -> None:
    tag = release_tag(VERSION, "c" * 64)
    assert tag == f"data-0.1.0-abc123-{'a' * 12}-{'b' * 12}-c{'c' * 12}"


def test_lock_records_what_the_deploy_checks() -> None:
    manifest = {
        "database_sha256": "c" * 64,
        "database_bytes": 10,
        "content_sha256": "d" * 64,
        "data_version": VERSION,
        "built_at": "2026-11-28T00:00:00+00:00",
        "measurements": {"routes": 1},
        "schema_version": "1.1.0",
    }
    lock = lock_document(manifest, "data-x")
    assert lock["schema_version"] == "1.1.0"
    assert lock["release_tag"] == "data-x"
    assert lock["database_sha256"] == "c" * 64
    assert lock["data_version"] == VERSION
    assert "document" not in str(lock)  # never any of the data itself


def test_only_a_private_data_repository_is_accepted() -> None:
    assert data_repo_is_private("PRIVATE\n")
    for other in ("PUBLIC", "INTERNAL", "", "private-ish"):
        assert not data_repo_is_private(other)

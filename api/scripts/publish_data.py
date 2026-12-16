"""Publish the API database to the private data repository and write api/data.lock.json
(specs/006 FR-020, research R8, quickstart.md section 6).

    uv run python scripts/publish_data.py            # upload with gh, then write the lock
    uv run python scripts/publish_data.py --lock-only  # write the lock, no upload

The database never enters this public repository: only its checksum, size, data version,
measurements and release tag do. Needs the GitHub CLI (`gh`), signed in with access to the
private repository, which the owner creates once.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
DATABASE = REPO / "data" / "derived" / "phase1" / "api" / "travelcheck.duckdb"
MANIFEST = REPO / "data" / "derived" / "phase1" / "serve_manifest.json"
LOCK = REPO / "api" / "data.lock.json"
DATA_REPO = "chrisbarreras/travel-check-data"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def release_tag(version: dict[str, str], content_sha256: str) -> str:
    """The data version's parts, then the content digest: tables added without changing the
    data version (``serve-search``, specs/007 research R2) give a new tag."""
    return (
        f"data-{version['code_version']}-{version['git_commit'][:12]}-"
        f"{version['config_sha256'][:12]}-{version['notes_sha256'][:12]}-"
        f"c{content_sha256[:12]}"
    )


def lock_document(manifest: dict[str, Any], tag: str) -> dict[str, Any]:
    return {
        "database_sha256": manifest["database_sha256"],
        "database_bytes": manifest["database_bytes"],
        "content_sha256": manifest["content_sha256"],
        "release_tag": tag,
        # The API opens only its own schema version (specs/007 review round 1).
        "schema_version": manifest["schema_version"],
        "data_repository": DATA_REPO,
        "data_version": manifest["data_version"],
        "built_at": manifest["built_at"],
        "measurements": manifest["measurements"],
    }


def data_repo_is_private(visibility: str) -> bool:
    """FR-020: the release that holds the database must not be downloadable by anyone
    (review round 7)."""
    return visibility.strip().upper() == "PRIVATE"


def gh(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=False)


def main(argv: list[str]) -> int:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if sha256(DATABASE) != manifest["database_sha256"]:
        print(f"{DATABASE} does not match {MANIFEST}: run `flight-pipeline serve`", file=sys.stderr)
        return 1
    tag = release_tag(manifest["data_version"], manifest["content_sha256"])
    if "--lock-only" not in argv:
        seen = gh("repo", "view", DATA_REPO, "--json", "visibility", "--jq", ".visibility")
        if seen.returncode != 0:
            print(
                f"{DATA_REPO} is not reachable: create it as a private repository first "
                "(quickstart.md section 6)",
                file=sys.stderr,
            )
            return 1
        if not data_repo_is_private(seen.stdout):
            print(
                f"{DATA_REPO} is {seen.stdout.strip() or 'of unknown visibility'}: the database "
                "is uploaded only to a private repository (FR-020)",
                file=sys.stderr,
            )
            return 1
        if gh("release", "view", tag, "--repo", DATA_REPO).returncode != 0:
            made = gh(
                "release",
                "create",
                tag,
                "--repo",
                DATA_REPO,
                "--title",
                tag,
                "--notes",
                "API database for travel-check (specs/006-risk-api).",
            )
            if made.returncode != 0:
                print(made.stderr, file=sys.stderr)
                return 1
        # A tag names one build (its data version includes the commit). If it already holds
        # a database, it must be this one: replacing it would break the deploy of whatever
        # commit points at it (review round 3).
        listed = gh("release", "view", tag, "--repo", DATA_REPO, "--json", "assets")
        names = [a["name"] for a in json.loads(listed.stdout or "{}").get("assets", [])]
        if DATABASE.name in names:
            print(f"{tag} already has {DATABASE.name}; not replacing it", file=sys.stderr)
            lock = json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.exists() else {}
            if lock.get("release_tag") != tag or lock.get("database_sha256") != sha256(DATABASE):
                print(
                    "and it is not this database: rebuild or publish a new version", file=sys.stderr
                )
                return 1
            return 0
        up = gh("release", "upload", tag, str(DATABASE), "--repo", DATA_REPO)
        if up.returncode != 0:
            print(up.stderr, file=sys.stderr)
            return 1
        print(f"uploaded {DATABASE.name} to {DATA_REPO} release {tag}")
    document = lock_document(manifest, tag if "--lock-only" not in argv else "")
    LOCK.write_text(
        json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"wrote {LOCK}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

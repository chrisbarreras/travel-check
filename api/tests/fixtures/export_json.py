"""API responses for the web's tests (specs/006 research R10): the fixture database's
non-showcase route, as the API sends it, written to web/tests/fixtures/api/. The web tests
stand in for the API with these files, so they need no network.

Run ``uv run python -m tests.fixtures.export_json`` from ``api/`` after changing the fixture.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from tests.fixtures.build_fixture import REPO, SYNTHETIC_ROUTE, build
from travelcheck_api.app import create_app
from travelcheck_api.settings import Settings

OUT = REPO / "web" / "tests" / "fixtures" / "api"
EXPORTS = {
    f"routes/{SYNTHETIC_ROUTE}.json": f"/v1/routes/{SYNTHETIC_ROUTE}",
    "errors/reverse-LGA-LIT.json": "/v1/routes/LGA-LIT",
    "errors/not-covered-SEA-MIA.json": "/v1/routes/SEA-MIA",
}


def exports(db: Path) -> dict[str, bytes]:
    with TestClient(create_app(Settings(database=db))) as client:
        return {name: client.get(path).content for name, path in EXPORTS.items()}


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "travelcheck.duckdb"
        build(db)
        for name, data in exports(db).items():
            target = OUT / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            print(f"wrote {target}")


if __name__ == "__main__":
    main()

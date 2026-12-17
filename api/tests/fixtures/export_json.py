"""API responses for the web's tests (specs/006 research R10): the fixture database's
non-showcase route, as the API sends it, written to web/tests/fixtures/api/. The web tests
stand in for the API with these files, so they need no network.

Run ``uv run python -m tests.fixtures.export_json`` from ``api/`` after changing the fixture.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from tests.fixtures.build_fixture import REPO, build
from travelcheck_api.app import create_app
from travelcheck_api.settings import Settings

OUT = REPO / "web" / "tests" / "fixtures" / "api"
SYNTHETIC = [
    "LIT-BOS",
    "COS-BOS",
    "SAT-BOS",
    "SMF-LGA",
    "SJC-LGA",
    "IAH-BOS",
    "MCO-BOS",
    "HNL-LGA",
    "HNL-SFO",
    "SMF-BOS",
    "COS-SFO",
    "SAT-SFO",
]
# Lookups the web's tests use (specs/007-route-search): file name = flights[@date].
LOOKUPS = [
    "DL1565,DL557",
    "DL557,DL1565",
    "DL1565,DL557@2024-09-15",
    "DL1565,DL557@2026-03-14",
    "DL8001,DL8002@2025-04-27",
    "DL8001,DL8002@2025-05-02",
    "DL8101,DL8102@2025-06-30",
    "DL8101,DL8102@2025-02-17",  # specs/011 round 4: the numbers flew no covered trip that day
    "DL1565",
    "DL4444,DL557",
    "AF3584,DL557",
    "DL2565,DL557@2024-09-15",
    "DL8002@2025-04-27",
    "DL8002,DL8001@2025-04-27",  # specs/011 round 6: reversed, on a day without a connection
    # specs/008-coverage-fallbacks: one per not-covered reason, a number on two legs, a thin record
    "DL7001,DL7002",
    "DL7011,DL7012",
    "DL7021,DL7022",
    "DL8201,DL8202",  # specs/011 round 5: both pairs are part of a covered two-stop trip
    "DL8202,DL8203",
    "DL7031,DL7032",
    "DL7041",
    "DL7051",
    "DL7061",
    "DL7062",
    "DL7063",
    "DL7064",
    "DL7071",
    "DL7081,DL7082",
    "DL7091,UA7092",
    "DL7101,DL7102",
    "AA7111,AS7112",
    "DL7032,DL7031",
    # review round 2
    "DL7031,DL7041",
    "DL7121",
    "DL7141,DL7142",
    "DL7151",
    "DL7152",
    "DL7131,DL7132",
    "DL7001,DL7002@2024-07-05",
    "DL7001,DL7002@2026-03-14",
]
# specs/010-multi-stop: three flights.
TRIPS = [
    "DL8201,DL8202,DL8203",
    "DL8203,DL8202,DL8201",
    "DL8201,DL8202,DL8203@2024-07-01",
    "DL8201,DL8202,DL8203@2024-07-12",
    "DL8201,DL8202,DL8203@2024-07-07",
    "DL8201,DL8202,DL8203@2024-07-08",
    "DL8201,DL8202,DL8203@2026-03-14",
    "DL8201,DL8212,DL8203",
    "DL8201,DL9999,DL8203",
    "DL8231,DL8232,DL8233",
    "DL8231,DL8232,DL8233@2025-06-30",
    "DL8231,DL8232,DL8233@2026-03-14",
    "DL8231,DL8232,DL8233@2026-07-14",
]


def lookup_path(name: str, endpoint: str = "/v1/lookup") -> str:
    flights, _, date = name.partition("@")
    return f"{endpoint}?flights={flights}" + (f"&date={date}" if date else "")


EXPORTS = {
    **{f"routes/{r}.json": f"/v1/routes/{r}" for r in [*SYNTHETIC, "LIT-LGA"]},
    "errors/reverse-LGA-LIT.json": "/v1/routes/LGA-LIT",
    "errors/not-covered-SEA-MIA.json": "/v1/routes/SEA-MIA",
    "airports.json": "/v1/airports",
    "small-samples/LIT-BOS.json": "/v1/routes/LIT-BOS/small-samples",
    "small-samples/HNL-SFO.json": "/v1/routes/HNL-SFO/small-samples",
    "small-samples/SMF-BOS.json": "/v1/routes/SMF-BOS/small-samples",
    "small-samples/COS-SFO.json": "/v1/routes/COS-SFO/small-samples",
    "small-samples/SAT-SFO.json": "/v1/routes/SAT-SFO/small-samples",
    "coverage/LIT-COS.json": "/v1/coverage/LIT-COS",
    "coverage/LGA-LIT.json": "/v1/coverage/LGA-LIT",
    **{f"lookup/{n}.json": lookup_path(n) for n in LOOKUPS},
    **{f"two-stop/lookup/{n}.json": lookup_path(n, "/v1/two-stop/lookup") for n in TRIPS},
    **{f"two-stop/routes/{r}.json": f"/v1/two-stop/routes/{r}" for r in ["LIT-LGA", "LIT-ANC"]},
    "two-stop/airports.json": "/v1/two-stop/airports",
    "coverage/LIT-ANC.json": "/v1/coverage/LIT-ANC",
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

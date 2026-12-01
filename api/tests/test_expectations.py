"""The cross-check file is current (specs/006 SC-003)."""

import json

from scripts.expectations import TARGET, TRANSFERS, main


def test_expectations_file_is_current() -> None:
    assert main(["--check"]) == 0


def test_expectations_cover_every_itinerary_at_every_transfer() -> None:
    data = json.loads(TARGET.read_text(encoding="utf-8"))
    ids = {(c["route_id"], c["itinerary_id"]) for c in data["cases"]}
    assert len(data["cases"]) == len(ids) * len(TRANSFERS)
    assert any(c["status"] == "insufficient_data" for c in data["cases"])
    assert len({c["route_id"] for c in data["cases"]}) >= 20  # SC-003

"""GET /v1/coverage/{pair} (specs/008-coverage-fallbacks US4)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from flight_pipeline.api_models import PairCoverage


def coverage(client: TestClient, pair: str) -> PairCoverage:
    r = client.get(f"/v1/coverage/{pair}")
    assert r.status_code == 200, r.text
    return PairCoverage.model_validate_json(r.content)


def test_covered_and_reverse(client: TestClient) -> None:
    c = coverage(client, "LIT-LGA")
    assert c.covered
    assert "ATL" in c.hubs_from_origin
    r = coverage(client, "LGA-LIT")
    assert not r.covered
    assert r.reverse_covered


def test_neither_direction_names_the_hubs(client: TestClient) -> None:
    c = coverage(client, "lit-sea")
    assert (c.origin, c.dest, c.covered, c.reverse_covered) == ("LIT", "SEA", False, False)
    assert c.hubs_from_origin
    assert c.hubs_to_dest == []


def test_malformed_pairs(client: TestClient) -> None:
    for bad in ("LIT", "LIT-LIT", "LITT-SEA"):
        assert client.get(f"/v1/coverage/{bad}").status_code == 400

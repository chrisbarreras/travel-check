"""Browser requests from the explorer's own addresses only; GET and HEAD only
(specs/006 FR-013, contracts/api.md)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize(
    "origin",
    [
        "https://chrisbarreras.github.io",
        "https://travelcheck.barreras.codes",
        "http://localhost:5173",
        "http://localhost:4173",
    ],
)
def test_allowed_origins_get_cors_headers(client: TestClient, origin: str) -> None:
    r = client.get("/v1/routes/LIT-LGA", headers={"Origin": origin})
    assert r.headers["access-control-allow-origin"] == origin


def test_other_origins_get_none(client: TestClient) -> None:
    r = client.get("/v1/routes/LIT-LGA", headers={"Origin": "https://example.com"})
    assert r.status_code == 200
    assert "access-control-allow-origin" not in r.headers


def test_preflight_allows_get_only(client: TestClient) -> None:
    ok = client.options(
        "/v1/routes/LIT-LGA",
        headers={
            "Origin": "https://chrisbarreras.github.io",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert ok.status_code == 200
    assert "GET" in ok.headers["access-control-allow-methods"]
    assert "POST" not in ok.headers["access-control-allow-methods"]
    bad = client.options(
        "/v1/routes/LIT-LGA",
        headers={
            "Origin": "https://chrisbarreras.github.io",
            "Access-Control-Request-Method": "DELETE",
        },
    )
    assert bad.status_code == 400


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "PATCH"])
def test_writes_are_405(client: TestClient, method: str) -> None:
    assert client.request(method, "/v1/routes/LIT-LGA").status_code == 405


def test_head_is_allowed(client: TestClient) -> None:
    r = client.head("/v1/routes/LIT-LGA", headers={"Accept-Encoding": "identity"})
    assert r.status_code == 200
    assert r.content == b""
    full = client.get("/v1/routes/LIT-LGA", headers={"Accept-Encoding": "identity"})
    assert r.headers["content-length"] == str(len(full.content))

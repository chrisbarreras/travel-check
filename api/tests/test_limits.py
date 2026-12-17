"""Per-client request limits (specs/006 FR-011, SC-007, research R7)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from flight_pipeline.api_models import ApiError

from travelcheck_api.limits import RateLimiter, client_id
from travelcheck_api.settings import Limits, Settings

LOCK = Path(__file__).parents[1] / "data.lock.json"


def published(what: str) -> int:
    """How many ``routes`` or ``itineraries`` the published database holds."""
    return int(json.loads(LOCK.read_text(encoding="utf-8"))["measurements"][what])


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def test_route_documents_30_a_minute_then_retry_after() -> None:
    clock = Clock()
    limiter = RateLimiter(Limits(), clock)
    for _ in range(30):
        assert limiter.check("a", "route") is None
    wait = limiter.check("a", "route")
    assert wait is not None
    assert 1 <= wait <= 2
    assert limiter.check("b", "route") is None  # another client is unaffected
    clock.t += 2.0
    assert limiter.check("a", "route") is None


def test_whole_dataset_takes_over_24_hours_for_one_client() -> None:
    """SC-007: one client asking as fast as it is allowed needs over a day for every
    published route (600 an hour, after the first hour's full bucket)."""
    clock = Clock()
    limiter = RateLimiter(Limits(), clock)
    served = 0
    while served < published("routes"):
        wait = limiter.check("a", "route")
        if wait is None:
            served += 1
        else:
            clock.t += wait
    assert clock.t - 1000.0 > 24 * 3600


def test_other_endpoints_have_their_own_limit() -> None:
    clock = Clock()
    limiter = RateLimiter(Limits(), clock)
    for _ in range(30):
        limiter.check("a", "route")
    assert limiter.check("a", "other") is None
    for _ in range(119):
        assert limiter.check("a", "other") is None
    assert limiter.check("a", "other") is not None


def test_forgotten_clients_are_dropped() -> None:
    clock = Clock()
    limiter = RateLimiter(Limits(), clock, max_clients=10)
    for i in range(50):
        limiter.check(f"c{i}", "route")
        clock.t += 1.0
    assert len(limiter) <= 10


@pytest.mark.parametrize(
    ("forwarded", "peer", "expected"),
    [
        ("203.0.113.7, 198.51.100.9", "10.0.0.2", "198.51.100.9"),
        ("203.0.113.7", "10.0.0.2", "203.0.113.7"),
        (None, "198.51.100.4", "198.51.100.4"),
        ("", None, "unknown"),
    ],
)
def test_client_id(forwarded: str | None, peer: str | None, expected: str) -> None:
    assert client_id(forwarded, peer) == expected


@pytest.mark.parametrize(
    ("forwarded", "hops", "header", "expected"),
    [
        ("203.0.113.7, 198.51.100.9, 10.1.2.3", 1, None, "198.51.100.9"),
        ("forged, 198.51.100.9, 10.1.2.3", 1, None, "198.51.100.9"),
        ("10.1.2.3", 1, None, "peer"),  # fewer entries than trusted hops
        ("forged, 10.1.2.3", 0, "198.51.100.9", "198.51.100.9"),
        ("forged, 10.1.2.3", 0, "  ", "10.1.2.3"),  # empty header: fall back
    ],
)
def test_client_id_on_a_host(forwarded: str, hops: int, header: str | None, expected: str) -> None:
    assert client_id(forwarded, "peer", trusted_hops=hops, client_header=header) == expected


def test_app_reads_the_configured_header(fixture_db: Path) -> None:
    from travelcheck_api.app import create_app

    app = create_app(
        Settings(
            database=fixture_db,
            limits=Limits(route_per_minute=1),
            client_header="cf-connecting-ip",
        )
    )
    with TestClient(app) as c:
        a = {"CF-Connecting-IP": "198.51.100.1", "X-Forwarded-For": "1.1.1.1"}
        b = {"CF-Connecting-IP": "198.51.100.2", "X-Forwarded-For": "1.1.1.1"}
        assert c.get("/v1/routes/LIT-LGA", headers=a).status_code == 200
        assert c.get("/v1/routes/LIT-LGA", headers=b).status_code == 200
        assert c.get("/v1/routes/LIT-LGA", headers=a).status_code == 429


def test_app_answers_429_with_retry_after(fixture_db: Path) -> None:
    from travelcheck_api.app import create_app

    app = create_app(Settings(database=fixture_db, limits=Limits(route_per_minute=2)))
    with TestClient(app) as c:
        assert c.get("/v1/routes/LIT-LGA").status_code == 200
        assert c.get("/v1/routes/COS-LGA").status_code == 200
        r = c.get("/v1/routes/IAH-SFO")
        assert r.status_code == 429
        err = ApiError.model_validate(r.json())
        assert err.error == "too_many_requests"
        assert r.headers["retry-after"] == str(err.retry_after_s)
        assert c.get("/v1/health").status_code == 200  # never limited
        assert c.get("/v1/routes").status_code == 200  # a different limit


def test_spoofed_first_entries_share_one_bucket(fixture_db: Path) -> None:
    """A client that invents a new first X-Forwarded-For entry per request is still one
    client: the proxy-appended last entry decides (review round 1)."""
    from travelcheck_api.app import create_app

    app = create_app(Settings(database=fixture_db, limits=Limits(route_per_minute=2)))
    with TestClient(app) as c:
        codes = [
            c.get(
                "/v1/routes/LIT-LGA",
                headers={"X-Forwarded-For": f"10.9.9.{i}, 203.0.113.50"},
            ).status_code
            for i in range(4)
        ]
    assert codes == [200, 200, 429, 429]


def test_every_itinerary_takes_over_24_hours_for_one_client() -> None:
    """SC-007 through the itinerary endpoint: every published itinerary (review round 2)."""
    clock = Clock()
    limiter = RateLimiter(Limits(), clock)
    served = 0
    while served < published("itineraries"):
        wait = limiter.check("a", "other")
        if wait is None:
            served += 1
        else:
            clock.t += wait
    assert clock.t - 1000.0 > 24 * 3600

"""GET /v1/lookup (specs/007-route-search contracts/api.md, FR-007 to FR-010, research R5).

Fixture facts (tests/fixtures/build_fixture.py):
- DL1565 then DL557 is LIT-ATL-LGA:DL0530+DL0930, and three synthetic copies with slots of
  their own (LIT-ATL-LGA:SYNTHETIC-EXTRA, LIT-ATL-BOS:SYNTHETIC-OK and -THIN, which has
  insufficient data). The real one's inbound flew as DL2565 for its first 30 days.
- DL8101 then DL8102 (SJC-LGA) has an outbound that leaves the day after the inbound.
- DL8001 then DL8002 (MCO-BOS) also flew on days 300-309 without connecting.
- On day 305 they were scheduled to connect, but actual times are missing.
- DL8101 also flies on the last day; its outbound would leave after the period.
- DL4444 is in the data on no covered slot; AF3584 is not in the data at all.
"""

from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path
from typing import Any

import duckdb
import pytest
from fastapi.testclient import TestClient
from flight_pipeline.api_models import Lookup, TripDay
from flight_pipeline.serve_search import day_mask, mask_offsets

from travelcheck_api.lookup import day_rank, lookup
from travelcheck_api.store import Store

REAL = "LIT-ATL-LGA:DL0530+DL0930"


def get(client: TestClient, **params: str) -> Lookup:
    r = client.get("/v1/lookup", params=params)
    assert r.status_code == 200, r.text
    return Lookup.model_validate_json(r.content)


def ids(lookup: Lookup) -> list[str]:
    return [m.itinerary_id for m in lookup.matches]


def test_two_numbers_without_a_date(client: TestClient) -> None:
    got = get(client, flights="DL1565,DL557")
    assert got.outcome == "found"
    assert not got.swapped
    assert set(ids(got)) == {
        REAL,
        "LIT-ATL-LGA:SYNTHETIC-EXTRA",
        "LIT-ATL-BOS:SYNTHETIC-OK",
        "LIT-ATL-BOS:SYNTHETIC-THIN",
    }
    assert got.total_matches == 4
    assert ids(got)[-1] == "LIT-ATL-BOS:SYNTHETIC-THIN"  # insufficient data last
    real = next(m for m in got.matches if m.itinerary_id == REAL)
    assert [(leg.role, leg.flight_number) for leg in real.legs] == [
        ("inbound", "DL1565"),
        ("outbound", "DL557"),
    ]
    assert real.legs[0].share_of_days < 1  # the number changed for 30 days
    assert real.on_date is None
    assert real.month is None
    assert [f.in_data for f in got.flights] == [True, True]


def test_the_result_is_the_documents(client: TestClient) -> None:
    got = get(client, flights="DL1565,DL557")
    real = next(m for m in got.matches if m.itinerary_id == REAL)
    doc = client.get("/v1/routes/LIT-LGA").json()
    it = next(i for i in doc["route"]["itineraries"] if i["itinerary_id"] == REAL)
    assert real.result.model_dump() == it["result"]
    assert real.dep_local_min == it["schedule"]["dep_local_min"]
    assert real.layover_min == it["schedule"]["layover_min"]


def test_matches_by_the_days_actual_number(client: TestClient) -> None:
    assert ids(get(client, flights="DL2565,DL557")) == [REAL]
    early = get(client, flights="DL2565,DL557", date="2024-07-03")
    assert early.outcome == "found"
    assert ids(early) == [REAL]
    assert early.matches[0].on_date == "connected"
    assert early.matches[0].numbers_on_date is True
    # On those days the real itinerary did not fly DL1565: the copies that did are matched.
    assert REAL not in ids(get(client, flights="DL1565,DL557", date="2024-07-03"))
    later = get(client, flights="DL1565,DL557", date="2024-09-15")  # after the change
    assert REAL in ids(later)


def test_an_old_number_after_the_change_does_not_deny_the_connection(client: TestClient) -> None:
    """Review round 1: DL2565 was the inbound number only for the first 30 days. On a later
    day the itinerary still connected, under DL1565: say so, never "did not connect"."""
    got = get(client, flights="DL2565,DL557", date="2024-09-15")
    assert got.outcome == "found"
    [m] = got.matches
    assert m.itinerary_id == REAL
    assert m.numbers_on_date is False
    assert m.on_date == "connected"


def test_reversed_order_is_found_and_labelled(client: TestClient) -> None:
    got = get(client, flights="DL557,DL1565")
    assert got.swapped
    assert REAL in ids(got)
    assert got.matches[0].legs[0].flight_number == "DL1565"


def test_overnight_outbound(client: TestClient) -> None:
    got = get(client, flights="DL8101,DL8102", date="2024-07-01")
    assert got.outcome == "found"
    assert got.matches[0].on_date == "connected"
    assert got.matches[0].numbers_on_date is True
    assert got.matches[0].route_id == "SJC-LGA"
    # The outbound flight on 2 July belongs to the connection that left on 1 July.
    out = get(client, flights="DL8102", date="2024-07-02")
    assert out.matches[0].on_date == "connected"
    assert out.matches[0].numbers_on_date is True


def test_not_on_date(client: TestClient) -> None:
    got = get(client, flights="DL8001,DL8002", date="2025-04-27")  # day 300
    assert got.outcome == "not_on_date"
    assert [m.on_date for m in got.matches] == ["not_connected"]
    assert [m.numbers_on_date for m in got.matches] == [True]
    assert got.matches[0].result.paired_days == 300
    day_before = get(client, flights="DL8001,DL8002", date="2025-04-26")
    assert day_before.outcome == "found"


def test_reversed_numbers_on_a_day_without_a_connection_say_so(client: TestClient) -> None:
    """specs/011 review round 6: the covered trip is the other order's, and the page names it."""
    got = get(client, flights="DL8002,DL8001", date="2025-04-27")
    assert (got.outcome, got.swapped) == ("not_on_date", True)
    assert [(m.origin, m.dest) for m in got.matches] == [("MCO", "BOS")]


def test_with_a_date_the_order_flown_that_day_wins(fixture_db: Path, tmp_path: Path) -> None:
    """specs/011 review round 6: numbers covered in one order for most of the year, and in the
    other on day 10, as the airline reused them."""
    path = tmp_path / "seasons.duckdb"
    shutil.copy(fixture_db, path)
    n, day = 365, 10
    with duckdb.connect(str(path)) as con:
        for number in (8001, 8002):
            con.execute(
                "UPDATE flight_slots SET day_mask = ? WHERE number = ?",
                [day_mask((d for d in range(n) if d != day), n), number],
            )
        for number, column in ((8002, "slot_in"), (8001, "slot_out")):
            con.execute(
                "INSERT INTO flight_slots (airline, number, slot_id, days, share, day_mask) "
                f"SELECT 'DL', ?, {column}, 1, 0.01, ? FROM search_itineraries "
                "WHERE itinerary_id = ?",
                [number, day_mask([day], n), REAL],
            )
    store = Store.open(path)
    flights = [("DL", 8001), ("DL", 8002)]
    start = dt.date(2024, 7, 1)
    try:
        asked = lookup(store, flights, start)
        assert (asked.swapped, [m.route_id for m in asked.matches]) == (False, ["MCO-BOS"])
        other = lookup(store, flights, start + dt.timedelta(days=day))
        assert (other.outcome, other.swapped, ids(other)) == ("found", True, [REAL])
        assert [m.numbers_on_date for m in other.matches] == [True]
        assert not lookup(store, flights, None).swapped  # without a date, the asked order
    finally:
        store.close()


def test_a_number_that_moves_to_the_other_flight_of_a_trip(
    fixture_db: Path, tmp_path: Path
) -> None:
    """specs/011 review round 7: DL8001 flies MCO-BOS's first flight, but its second flight on
    days 10 and 300 (no connection). It is judged by the flight it flew that day."""
    path = tmp_path / "moved.duckdb"
    shutil.copy(fixture_db, path)
    n, moved = 365, (10, 300)
    with duckdb.connect(str(path)) as con:
        con.execute(
            "UPDATE flight_slots SET day_mask = ?, share = 0.4 WHERE number = 8001",
            [day_mask((d for d in range(n) if d not in moved), n)],
        )
        con.execute(
            "INSERT INTO flight_slots (airline, number, slot_id, days, share, day_mask) "
            "SELECT 'DL', 8001, slot_out, 2, 0.6, ? FROM search_itineraries "
            "WHERE route_id = 'MCO-BOS'",
            [day_mask(moved, n)],
        )
    store = Store.open(path)
    start = dt.date(2024, 7, 1)

    def state(flights: list[tuple[str, int]], day: int | None) -> tuple[str, list[object]]:
        got = lookup(store, flights, None if day is None else start + dt.timedelta(days=day))
        ms = [m for m in got.matches if m.route_id == "MCO-BOS"]
        return got.outcome, [(m.legs[0].role, m.on_date, m.numbers_on_date) for m in ms]

    one = [("DL", 8001)]
    try:
        assert state(one, 9) == ("found", [("inbound", "connected", True)])
        assert state(one, 10) == ("found", [("outbound", "connected", True)])
        assert state(one, 300) == ("not_on_date", [("outbound", "not_connected", True)])
        assert state(one, None) == ("found", [("outbound", None, None)])  # the larger share
    finally:
        store.close()


def test_either_flight_keeps_the_number_that_flew_that_day(
    fixture_db: Path, tmp_path: Path
) -> None:
    """Review round 7: DL4444 flew MCO-BOS's first flight on day 20 only, DL7041 the days after;
    the two never fly one itinerary together, and each card speaks for the one that flew."""
    path = tmp_path / "either.duckdb"
    shutil.copy(fixture_db, path)
    with duckdb.connect(str(path)) as con:
        for number, days in ((4444, [20]), (7041, [21, 22])):
            con.execute(
                "INSERT INTO flight_slots (airline, number, slot_id, days, share, day_mask) "
                "SELECT 'DL', ?, slot_in, 1, 0.01, ? FROM search_itineraries "
                "WHERE route_id = 'MCO-BOS'",
                [number, day_mask(days, 365)],
            )
    store = Store.open(path)
    try:
        for flights in ([("DL", 4444), ("DL", 7041)], [("DL", 7041), ("DL", 4444)]):
            for day, code in ((20, "DL4444"), (21, "DL7041")):
                got = lookup(store, flights, dt.date(2024, 7, 1) + dt.timedelta(days=day))
                [m] = [m for m in got.using_either if m.route_id == "MCO-BOS"]
                assert (m.legs[0].flight_number, m.numbers_on_date) == (code, True)
    finally:
        store.close()


def test_day_rank() -> None:
    flown: tuple[bool, TripDay] = (True, "connected")
    not_flown: tuple[bool, TripDay] = (False, "connected")
    off: tuple[bool, TripDay] = (True, "not_connected")
    assert day_rank([off, flown, not_flown]) == 0
    assert day_rank([(True, "outside_data")]) == 0
    assert day_rank([off, not_flown]) == 1
    assert day_rank([not_flown]) == 2
    assert day_rank([]) == 3


def test_a_day_on_which_the_numbers_flew_no_covered_trip(client: TestClient) -> None:
    """specs/011 review round 4: the matches did not connect, and none had the numbers that day.
    The page needs both to avoid saying that the asked flights did not connect."""
    got = get(client, flights="DL8101,DL8102", date="2025-02-17")
    assert got.outcome == "not_on_date"
    assert [(m.on_date, m.numbers_on_date) for m in got.matches] == [("not_connected", False)]


def test_a_day_without_actual_times_was_still_scheduled(client: TestClient) -> None:
    """specs/011 FR-009: the day is not counted, which is not "did not connect"."""
    for flights in ("DL8001,DL8002", "DL8001", "DL8002"):
        got = get(client, flights=flights, date="2025-05-02")  # day 305
        assert got.outcome == "found"
        assert [m.on_date for m in got.matches] == ["not_counted"]


@pytest.mark.parametrize("flights", ["DL8101,DL8102", "DL8101"])
def test_a_day_that_ends_after_the_data_is_not_known(client: TestClient, flights: str) -> None:
    got = get(client, flights=flights, date="2025-06-30")
    assert got.outcome == "found"
    assert [m.on_date for m in got.matches] == ["outside_data"]
    # The outbound's number on 1 July 2025 is not in the data: nothing is said about it.
    assert [m.numbers_on_date for m in got.matches] == [True]


def test_a_day_that_begins_before_the_data_is_not_known(client: TestClient) -> None:
    """DL8102 on the first day belongs to a connection that left the day before."""
    got = get(client, flights="DL8102", date="2024-07-01")
    assert got.outcome == "found"
    assert [m.on_date for m in got.matches] == ["outside_data"]


def test_date_outside_the_period_gives_the_same_month(client: TestClient) -> None:
    got = get(client, flights="DL1565,DL557", date="2026-03-14")
    assert got.date_in_period is False
    assert got.history_month == "2025-03"
    for m in got.matches:
        assert m.month is not None
        assert m.month.month == "2025-03"
        assert m.on_date is None
        if m.month.status != "ok":
            assert m.month.rate is None
    early = get(client, flights="DL1565,DL557", date="2019-08-01")
    assert early.history_month == "2024-08"


@pytest.mark.parametrize("date", ["2024-07-01", "2025-06-30"])
def test_period_edges_are_inside(client: TestClient, date: str) -> None:
    assert get(client, flights="DL1565", date=date).date_in_period is True


def test_one_number_lists_both_roles(client: TestClient) -> None:
    inbound = get(client, flights="DL1565")
    assert inbound.outcome == "found"
    assert all(m.legs[0].role == "inbound" for m in inbound.matches)
    assert inbound.total_matches >= 5
    outbound = get(client, flights="DL557")
    assert all(m.legs[0].role == "outbound" for m in outbound.matches)
    assert len(inbound.flights) == 1


def test_number_not_in_data(client: TestClient) -> None:
    got = get(client, flights="AF3584,DL557")
    assert got.outcome == "number_not_in_data"
    assert got.matches == []
    assert got.total_matches == 0
    assert [f.in_data for f in got.flights] == [False, True]


def test_no_covered_connection_lists_either_flight(client: TestClient) -> None:
    got = get(client, flights="DL4444,DL557")
    assert got.outcome == "no_covered_connection"
    assert got.matches == []
    assert got.using_either
    assert all(any(leg.flight_number == "DL557" for leg in m.legs) for m in got.using_either)
    alone = get(client, flights="DL4444")
    assert alone.outcome == "no_covered_connection"
    assert alone.using_either == []


@pytest.mark.parametrize("flights", ["dl1565,dl557", "DL01565,DL0557", " DL1565 , DL 557"])
def test_numbers_are_normalized(client: TestClient, flights: str) -> None:
    assert REAL in ids(get(client, flights=flights))


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"flights": ""},
        {"flights": "DL"},
        {"flights": "DL12345"},
        {"flights": "DAL988"},
        {"flights": "DL0"},
        {"flights": "DL1,DL2,DL3"},
        {"flights": "DL1", "date": "14/03/2025"},
        {"flights": "DL1", "date": "2025-02-30"},
        {"flights": "DL1", "date": "1999-01-01"},
    ],
)
def test_bad_parameters(client: TestClient, params: dict[str, Any]) -> None:
    r = client.get("/v1/lookup", params=params)
    assert r.status_code == 400
    assert r.json()["error"] == "bad_request"


def test_cached_deterministic_and_limited_as_other(client: TestClient) -> None:
    a = client.get("/v1/lookup", params={"flights": "DL1565"})
    b = client.get("/v1/lookup", params={"flights": "DL1565"})
    assert a.content == b.content
    assert a.headers["Cache-Control"] == "public, max-age=3600"
    assert a.headers["ETag"] == b.headers["ETag"]
    for _ in range(40):  # above the route-document limit of 30
        assert client.get("/v1/lookup", params={"flights": "DL557"}).status_code == 200


def test_matches_are_capped_at_50(monkeypatch: pytest.MonkeyPatch, client: TestClient) -> None:
    from travelcheck_api import lookup as module

    monkeypatch.setattr(module, "MAX_LOOKUP_MATCHES", 2)
    got = get(client, flights="DL1565")
    assert len(got.matches) == 2
    assert got.total_matches >= 5


@pytest.mark.parametrize("flights", ["DL8001", "DL8002"])
def test_one_number_on_a_day_without_a_connection(client: TestClient, flights: str) -> None:
    """Review round 1: a same-day outbound flight on day 300 belongs to day 300's
    connection, which did not happen; never to the day before's."""
    got = get(client, flights=flights, date="2025-04-27")
    assert got.outcome == "not_on_date"
    assert [m.on_date for m in got.matches] == ["not_connected"]
    before = get(client, flights=flights, date="2025-04-26")
    assert before.outcome == "found"


def test_an_outbound_dated_the_day_before(fixture_db: Path, tmp_path: Path) -> None:
    """specs/011 FR-009: from Guam, the second flight is dated the day before the first. The
    overnight trip of the fixture is given that offset, and its second flight's days move."""
    path = tmp_path / "guam.duckdb"
    shutil.copy(fixture_db, path)
    with duckdb.connect(str(path)) as con:
        con.execute("UPDATE search_itineraries SET out_day_offset = -1 WHERE route_id = 'SJC-LGA'")
        [(paired,)] = con.execute(
            "SELECT paired_mask FROM search_itineraries WHERE route_id = 'SJC-LGA'"
        ).fetchall()
        first, last = mask_offsets(bytes(paired))[0], mask_offsets(bytes(paired))[-1]
    start = dt.date(2024, 7, 1)
    store = Store.open(path)
    try:

        def state(day: int) -> list[str | None]:
            got = lookup(store, [("DL", 8102)], start + dt.timedelta(days=day))
            return [m.on_date for m in got.matches]

        assert state(first) == ["connected"]  # the trip that left a day later
        assert state(last - 1) == ["connected"]
        assert state(364) == ["outside_data"]  # its first flight is dated after the data
    finally:
        store.close()

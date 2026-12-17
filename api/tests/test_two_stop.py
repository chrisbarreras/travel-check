"""Two-stop trips (specs/010-multi-stop contracts/api.md). The fixture's trips and their
hand-counted days are in tests/fixtures/two_stop.py."""

from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient
from flight_pipeline.api_models import AirportList, TwoStopLookup, TwoStopRoute
from flight_pipeline.serve_search import day_mask

from travelcheck_api.store import Store
from travelcheck_api.two_stop import trip_lookup

MAIN = "DL8201,DL8202,DL8203"


def look(client: TestClient, flights: str, date: str | None = None) -> TwoStopLookup:
    params = {"flights": flights} | ({"date": date} if date else {})
    r = client.get("/v1/two-stop/lookup", params=params)
    assert r.status_code == 200, r.text
    return TwoStopLookup.model_validate_json(r.content)


def test_three_flights_of_a_covered_trip(client: TestClient) -> None:
    got = look(client, MAIN)
    assert (got.outcome, got.total_matches, got.travel_order) == ("found", 1, None)
    [m] = got.matches
    t = m.trip
    assert [(leg.origin, leg.dest, leg.flight_number) for leg in t.legs] == [
        ("LIT", "ATL", "DL8201"),
        ("ATL", "SEA", "DL8202"),
        ("SEA", "ANC", "DL8203"),
    ]
    assert (t.paired_days, t.count_worked, t.excluded_quality) == (363, 357, 1)
    assert t.rate == pytest.approx(357 / 363, abs=1e-6)
    assert [c.failed_here for c in t.connections] == [3, 3]
    # Alone: ATL fails on days 0, 2 and 4; SEA on days 1 to 5.
    assert [c.count_feasible for c in t.connections] == [360, 358]
    assert m.number_shares == pytest.approx([1, 355 / 365, 1], abs=1e-6)
    assert (m.on_date, m.numbers_on_date) == (None, None)
    assert got.parameters.min_sold_passengers == 10
    assert "whole trip worked" in got.definition
    # Each flight's own record, in the asked order.
    assert [(r.flight.code(), r.total_legs) for r in got.records] == [
        ("DL8201", 1),
        ("DL8202", 1),
        ("DL8203", 1),
    ]


@pytest.mark.parametrize("asked", ["DL8203,DL8202,DL8201", "dl8202, DL08201 ,DL8203"])
def test_another_order_is_found_and_said(client: TestClient, asked: str) -> None:
    got = look(client, asked)
    assert got.outcome == "found"
    assert got.travel_order == ["DL8201", "DL8202", "DL8203"]
    assert [r.flight.code() for r in got.records] == [f.code() for f in got.flights]
    assert got.matches[0].trip.legs[0].flight_number == "DL8201"


def test_flights_in_the_data_that_form_no_trip(client: TestClient) -> None:
    got = look(client, "DL8201,DL8212,DL8203")
    assert (got.outcome, got.matches, got.total_matches) == ("no_covered_trip", [], 0)
    assert [r.legs[0].flight_number for r in got.records] == ["DL8201", "DL8212", "DL8203"]


def test_a_number_that_is_not_in_the_data(client: TestClient) -> None:
    got = look(client, "DL8201,DL9999,DL8203")
    assert got.outcome == "number_not_in_data"
    assert [f.in_data for f in got.flights] == [True, False, True]
    assert got.records[1].total_legs == 0


@pytest.mark.parametrize(
    ("date", "outcome", "on_date", "numbers"),
    [
        ("2024-07-01", "found", "connected", True),  # day 0: scheduled to connect, though it failed
        ("2024-07-12", "found", "connected", False),  # day 11: the second flight was DL8292
        ("2024-07-07", "found", "not_counted", True),  # day 6: no actual times
        ("2024-07-08", "not_on_date", "not_connected", False),  # day 7: no third flight
    ],
)
def test_a_date_in_the_period(
    client: TestClient, date: str, outcome: str, on_date: str, numbers: bool
) -> None:
    got = look(client, MAIN, date)
    assert (got.outcome, got.date_in_period, got.history_month) == (outcome, True, None)
    [m] = got.matches
    assert (m.on_date, m.numbers_on_date) == (on_date, numbers)


def test_with_a_date_the_order_flown_that_day_wins(fixture_db: Path, tmp_path: Path) -> None:
    """specs/011 review round 6: on day 20 the same three numbers fly another trip, in reverse."""
    path = tmp_path / "seasons.duckdb"
    shutil.copy(fixture_db, path)
    n, day = 365, 20
    with duckdb.connect(str(path)) as con:
        others = con.execute(
            "SELECT slot_id FROM two_stop_slots WHERE number IN (8231, 8232, 8233) ORDER BY number"
        ).fetchall()
        for number, (slot,) in zip((8203, 8202, 8201), others, strict=True):
            con.execute(
                "UPDATE two_stop_slots SET day_mask = ? WHERE number = ?",
                [day_mask((d for d in range(n) if d != day), n), number],
            )
            con.execute(
                "INSERT INTO two_stop_slots (airline, number, slot_id, share, day_mask) "
                "VALUES ('DL', ?, ?, 0.01, ?)",
                [number, slot, day_mask([day, day + 1], n)],
            )
    store = Store.open(path)
    flights = [("DL", 8201), ("DL", 8202), ("DL", 8203)]
    start = dt.date(2024, 7, 1)
    try:
        assert trip_lookup(store, flights, start).travel_order is None
        assert trip_lookup(store, flights, None).travel_order is None
        other = trip_lookup(store, flights, start + dt.timedelta(days=day))
        assert other.travel_order == ["DL8203", "DL8202", "DL8201"]
        assert [m.numbers_on_date for m in other.matches] == [True]
    finally:
        store.close()


def test_a_trip_that_ends_after_the_data_is_not_called_unconnected(client: TestClient) -> None:
    """The third flight leaves after midnight, so nothing is known about the last day's trip."""
    got = look(client, "DL8231,DL8232,DL8233", "2025-06-30")
    [m] = got.matches
    assert (got.outcome, m.on_date, m.numbers_on_date) == ("found", "outside_data", True)


def test_a_number_used_for_some_days(client: TestClient) -> None:
    [m] = look(client, "DL8201,DL8292,DL8203", "2024-07-12").matches
    assert m.numbers_on_date is True
    assert m.number_shares[1] == pytest.approx(10 / 365, abs=1e-6)
    assert m.trip.legs[1].flight_number == "DL8202"  # the usual number


def test_a_date_outside_the_period_names_the_history_month(client: TestClient) -> None:
    got = look(client, MAIN, "2027-03-14")
    assert (got.date_in_period, got.history_month) == (False, "2025-03")
    [m] = got.matches
    assert m.on_date is None
    [month] = [x for x in m.trip.months if x.month == "2025-03"]
    assert (month.paired_days, month.count_worked, month.rate) == (31, 31, 1.0)


def test_too_few_days_give_no_rate(client: TestClient) -> None:
    [m] = look(client, "DL8231,DL8232,DL8233").matches
    assert (m.trip.status, m.trip.rate, m.trip.paired_days) == ("insufficient_data", None, 25)


@pytest.mark.parametrize("raw", [None, "", "DL1", "DL1,DL2", "DL1,DL2,DL3,DL4", "DL1,x,DL3"])
def test_three_numbers_are_required(client: TestClient, raw: str | None) -> None:
    r = client.get("/v1/two-stop/lookup", params={} if raw is None else {"flights": raw})
    assert r.status_code == 400
    assert "three flight numbers" in r.json()["message"]
    assert r.headers["cache-control"] == "no-store"


def test_a_date_that_cannot_be_read(client: TestClient) -> None:
    r = client.get("/v1/two-stop/lookup", params={"flights": MAIN, "date": "14/03/2025"})
    assert r.status_code == 400


def test_the_one_stop_lookup_still_takes_two_flights_at_most(client: TestClient) -> None:
    """FR-010: existing answers do not change."""
    assert client.get("/v1/lookup", params={"flights": MAIN}).status_code == 400


def route(client: TestClient, pair: str) -> TwoStopRoute:
    r = client.get(f"/v1/two-stop/routes/{pair}")
    assert r.status_code == 200, r.text
    return TwoStopRoute.model_validate_json(r.content)


def test_trips_between_two_airports_most_reliable_first(client: TestClient) -> None:
    got = route(client, "lit-lga")
    assert (got.route_id, got.total) == ("LIT-LGA", 2)
    assert [t.legs[0].flight_number for t in got.trips] == ["DL8211", "DL8221"]
    assert [(t.count_worked, t.paired_days) for t in got.trips] == [(365, 365), (292, 365)]
    assert got.trips[1].cancelled_days == 73


def test_a_pair_without_trips_is_an_empty_list(client: TestClient) -> None:
    got = route(client, "LIT-DEN")
    assert (got.trips, got.total) == ([], 0)


@pytest.mark.parametrize("pair", ["LIT", "LIT-LIT", "LIT-LGAX"])
def test_pairs_must_be_two_airports(client: TestClient, pair: str) -> None:
    assert client.get(f"/v1/two-stop/routes/{pair}").status_code == 400


def test_airports_of_two_stop_trips(client: TestClient) -> None:
    r = client.get("/v1/two-stop/airports")
    got = AirportList.model_validate_json(r.content)
    assert {a.code: a.destinations for a in got.airports} == {
        "ANC": [],
        "LAS": ["MCO"],
        "LGA": [],
        "LIT": ["ANC", "LGA"],
        "MCO": [],
    }
    assert next(a.city for a in got.airports if a.code == "ANC") == "Anchorage, AK"


def test_the_one_stop_airports_are_unchanged(client: TestClient) -> None:
    """FR-010: an airport that only two-stop trips serve is not in the one-stop list."""
    got = AirportList.model_validate_json(client.get("/v1/airports").content)
    assert "ANC" not in {a.code for a in got.airports}


def test_answers_are_revalidated(client: TestClient) -> None:
    first = client.get("/v1/two-stop/routes/LIT-ANC")
    again = client.get(
        "/v1/two-stop/routes/LIT-ANC", headers={"If-None-Match": first.headers["etag"]}
    )
    assert again.status_code == 304

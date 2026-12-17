"""Coverage fallbacks in the lookup (specs/008-coverage-fallbacks contracts/api.md).

Fixture flights (tests/fixtures/build_fixture.py FALLBACK_SLOTS), each flying 40 days from
the period's first day and arriving 30 minutes late on every fifth day of the year:
- DL7001 LIT-ATL and DL7002 SEA-LGA: no meeting airport;
- DL7011 LIT-MEM and DL7012 MEM-LGA: no connection at MEM is covered;
- DL7021 and DL7022 at ATL with a 15-minute layover;
- DL7031 LIT-ATL 08:00 and DL7032 ATL-BOS 09:00: within limits, never built;
- DL7041 on two legs; DL7051 on 10 days.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient
from flight_pipeline.api_models import Lookup
from flight_pipeline.fallbacks import band, hub_pool, time_of_day


def get(client: TestClient, flights: str, date: str | None = None) -> Lookup:
    params = {"flights": flights} | ({"date": date} if date else {})
    r = client.get("/v1/lookup", params=params)
    assert r.status_code == 200, r.text
    return Lookup.model_validate_json(r.content)


def late_days(days: int) -> int:
    start = dt.date(2024, 7, 1)
    return sum(1 for d in range(days) if (start + dt.timedelta(d)).timetuple().tm_yday % 5 == 0)


def test_no_meeting_airport(client: TestClient) -> None:
    got = get(client, "DL7001,DL7002")
    assert got.outcome == "no_covered_connection"
    nc = got.not_covered
    assert nc is not None
    assert nc.reason == "no_meeting_airport"
    assert (nc.first.dest, nc.second.origin) == ("ATL", "SEA")
    assert nc.hub_pool is None
    # Alternatives between the first flight's origin and the second's destination.
    assert got.alternatives_total > 0
    assert all(m.route_id == "LIT-LGA" for m in got.alternatives)
    assert len(got.alternatives) <= 5


def test_no_covered_connections_there(client: TestClient) -> None:
    nc = get(client, "DL7011,DL7012").not_covered
    assert nc is not None
    assert nc.reason == "no_covered_connections_there"
    assert nc.hub == "MEM"
    assert nc.layover_min == 60


def test_the_reasons_speak_for_one_stop_trips_only(client: TestClient) -> None:
    """specs/011 review round 5: both pairs are flown by a covered two-stop trip, so the page's
    texts for these reasons may only deny one-stop trips."""
    r = client.get("/v1/two-stop/lookup", params={"flights": "DL8201,DL8202,DL8203"})
    assert r.json()["outcome"] == "found"
    reasons = []
    for flights in ("DL8201,DL8202", "DL8202,DL8203"):
        nc = get(client, flights).not_covered
        assert nc is not None
        reasons.append((nc.reason, nc.hub))
    assert reasons == [("not_sold_or_rare", "ATL"), ("no_covered_connections_there", "SEA")]


def test_layover_outside_limits(client: TestClient) -> None:
    nc = get(client, "DL7021,DL7022").not_covered
    assert nc is not None
    assert nc.reason == "layover_outside_limits"
    assert nc.layover_min == 15
    assert (nc.min_connection_min, nc.max_layover_min) == (30, 240)


def test_not_sold_or_rare_with_a_recounted_hub_pool(client: TestClient, fixture_db: Path) -> None:
    got = get(client, "DL7031,DL7032")
    nc = got.not_covered
    assert nc is not None
    assert nc.reason == "not_sold_or_rare"
    pool = nc.hub_pool
    assert pool is not None
    assert (pool.hub, pool.band, pool.time_of_day) == ("ATL", "60_89", "morning")
    con = duckdb.connect(
        str(fixture_db), read_only=True, config={"memory_limit": "128MB", "threads": 1}
    )
    rows = con.execute(
        "SELECT layover_min, hub_arr_local_min, paired_days, count_feasible "
        "FROM search_itineraries "
        "WHERE hub = 'ATL' AND paired_days > 0"
    ).fetchall()
    con.close()
    same = [r for r in rows if band(r[0]) == "60_89" and time_of_day(r[1]) == "morning"]
    expected = hub_pool(
        "ATL",
        "60_89",
        "morning",
        itineraries=len(same),
        paired=sum(r[2] for r in same),
        feasible=sum(r[3] for r in same),
    )
    assert pool == expected


def test_reversed_pair_reasons_in_the_order_that_meets(client: TestClient) -> None:
    got = get(client, "DL7032,DL7031")
    nc = got.not_covered
    assert nc is not None
    assert nc.reason == "not_sold_or_rare"
    assert nc.first.flight_number == "DL7031"
    assert got.swapped  # review round 1: the page says the order was reversed
    assert not get(client, "DL7031,DL7032").swapped


def test_each_flight_record_is_a_recount(client: TestClient) -> None:
    got = get(client, "DL7031,DL7032")
    [a, b] = got.records
    assert [len(a.legs), len(b.legs)] == [1, 1]
    leg = a.legs[0]
    assert (leg.origin, leg.dest, leg.scheduled_days) == ("LIT", "ATL", 40)
    assert leg.on_time == 40 - late_days(40)
    assert (leg.cancelled, leg.diverted, leg.excluded) == (0, 0, 0)
    assert leg.status == "ok"
    assert leg.on_time_rate is not None


def test_a_number_on_two_legs(client: TestClient) -> None:
    [rec] = get(client, "DL7041").records
    assert [(leg.origin, leg.dest) for leg in rec.legs] == [("LIT", "ATL"), ("ATL", "LGA")]
    assert rec.total_legs == 2
    assert rec.legs[1].scheduled_days == 30


def test_a_thin_record_has_counts_not_a_rate(client: TestClient) -> None:
    [rec] = get(client, "DL7051").records
    leg = rec.legs[0]
    assert leg.status == "insufficient_data"
    assert leg.on_time_rate is None
    assert leg.small_sample is not None
    assert (leg.small_sample.observed_days, leg.small_sample.count) == (10, 10 - late_days(10))


def test_a_number_not_in_the_data_has_no_record(client: TestClient) -> None:
    got = get(client, "AF3584,DL557")
    assert got.records[0].legs == []
    assert got.records[0].total_legs == 0
    assert got.not_covered is None


def test_records_come_with_found_lookups_too(client: TestClient) -> None:
    got = get(client, "DL1565,DL557")
    assert got.outcome == "found"
    assert all(r.legs for r in got.records)
    assert got.not_covered is None
    assert got.alternatives == []


def test_thin_matches_carry_a_small_sample(client: TestClient) -> None:
    got = get(client, "DL1565,DL557")
    thin = next(m for m in got.matches if m.result.status == "insufficient_data")
    assert thin.small_sample is not None
    assert thin.small_sample.observed_days == thin.result.paired_days
    ok = next(m for m in got.matches if m.result.status == "ok")
    assert ok.small_sample is None


def test_small_samples_endpoint(client: TestClient) -> None:
    r = client.get("/v1/routes/LIT-BOS/small-samples")
    assert r.status_code == 200
    body = r.json()
    assert list(body["items"]) == ["LIT-ATL-BOS:SYNTHETIC-THIN"]
    assert body["parameters"]["small_sample_floor"] == 5
    # One day only: below the floor, no item.
    assert client.get("/v1/routes/SMF-LGA/small-samples").json()["items"] == {}
    assert client.get("/v1/routes/LGA-LIT/small-samples").json()["error"] == "reverse_covered"


# --- Review round 1 -----------------------------------------------------------------------


def test_returns_to_origin(client: TestClient) -> None:
    nc = get(client, "DL7101,DL7102").not_covered
    assert nc is not None
    assert nc.reason == "returns_to_origin"


def test_airlines_the_builder_never_pairs(client: TestClient) -> None:
    nc = get(client, "DL7091,UA7092").not_covered
    assert nc is not None
    assert nc.reason == "airlines_not_paired"
    assert nc.hub_pool is None


def test_partner_minimum_connection_time(client: TestClient) -> None:
    nc = get(client, "AA7111,AS7112").not_covered
    assert nc is not None
    assert nc.reason == "layover_outside_limits"
    assert (nc.layover_min, nc.min_connection_min) == (35, 45)


def test_a_hub_pool_with_too_few(client: TestClient) -> None:
    nc = get(client, "DL7081,DL7082").not_covered
    assert nc is not None
    assert nc.hub_pool is not None
    assert (nc.hub_pool.band, nc.hub_pool.time_of_day) == ("ge120", "evening")
    assert nc.hub_pool.status == "too_few"
    assert nc.hub_pool.rate is None


@pytest.mark.parametrize(
    ("number", "days", "small", "rate"),
    [
        ("DL7061", 4, False, False),
        ("DL7062", 5, True, False),
        ("DL7063", 29, True, False),
        ("DL7064", 30, False, True),
    ],
)
def test_records_at_the_floor_and_minimum(
    client: TestClient, number: str, days: int, small: bool, rate: bool
) -> None:
    [rec] = get(client, number).records
    leg = rec.legs[0]
    assert leg.scheduled_days == days
    assert (leg.small_sample is not None) == small
    assert (leg.on_time_rate is not None) == rate


def test_cancelled_diverted_and_excluded_days(client: TestClient) -> None:
    [rec] = get(client, "DL7071").records
    leg = rec.legs[0]
    assert (leg.cancelled, leg.diverted, leg.excluded) == (3, 1, 2)
    assert leg.on_time_rate == pytest.approx(leg.on_time / 38)


@pytest.mark.parametrize(
    ("route", "itinerary", "days"),
    [("HNL-SFO", "HNL-ATL-SFO:SYNTHETIC", 5), ("SMF-BOS", "SMF-DEN-BOS:SYNTHETIC", 29)],
)
def test_itinerary_small_samples_at_5_and_29_days(
    client: TestClient, route: str, itinerary: str, days: int
) -> None:
    items = client.get(f"/v1/routes/{route}/small-samples").json()["items"]
    assert items[itinerary]["observed_days"] == days


# --- Review round 2 -----------------------------------------------------------------------


def test_the_meeting_leg_need_not_be_the_most_flown(client: TestClient) -> None:
    """DL7041 flies LIT-ATL on 40 days and ATL-LGA on 30: after DL7031 (LIT-ATL) it meets at
    ATL on its second leg, so the flights meet, and the alternatives are LIT to LGA."""
    got = get(client, "DL7031,DL7041")
    nc = got.not_covered
    assert nc is not None
    assert nc.reason != "no_meeting_airport"
    assert (nc.second.origin, nc.second.dest) == ("ATL", "LGA")
    assert not got.swapped
    assert all(m.route_id == "LIT-LGA" for m in got.alternatives)


def test_records_show_ten_legs_with_the_total(client: TestClient) -> None:
    [rec] = get(client, "DL7121").records
    assert len(rec.legs) == 10
    assert rec.total_legs == 12
    deps = [leg.dep_local_min for leg in rec.legs]
    assert deps == sorted(deps)


@pytest.mark.parametrize("date", ["2024-07-05", "2026-03-14"])
def test_alternatives_say_nothing_about_the_day(client: TestClient, date: str) -> None:
    got = get(client, "DL7001,DL7002", date)
    assert got.alternatives
    for m in got.alternatives:
        assert m.on_date is None
        assert m.numbers_on_date is None
        assert (m.month is not None) == (date == "2026-03-14")
    # Records and the reason are full-period: the same as without a date.
    undated = get(client, "DL7001,DL7002")
    assert got.records == undated.records
    assert got.not_covered == undated.not_covered


# --- Review round 3 -----------------------------------------------------------------------


def test_a_second_flight_that_leaves_first(client: TestClient) -> None:
    """DL7131 arrives at 13:54 and DL7132 leaves at 10:25: never a 20-hour layover."""
    nc = get(client, "DL7131,DL7132").not_covered
    assert nc is not None
    assert nc.reason == "leaves_before_arrival"
    assert (nc.leaves_early_min, nc.layover_min) == (209, None)


@pytest.mark.parametrize(
    ("route", "days", "status"), [("COS-SFO", 4, "insufficient_data"), ("SAT-SFO", 30, "ok")]
)
def test_no_small_sample_at_4_or_30_days(
    client: TestClient, route: str, days: int, status: str
) -> None:
    [it] = client.get(f"/v1/routes/{route}").json()["route"]["itineraries"]
    assert (it["result"]["paired_days"], it["result"]["status"]) == (days, status)
    assert client.get(f"/v1/routes/{route}/small-samples").json()["items"] == {}


def test_the_published_parameters_decide(fixture_db: Path, tmp_path: Path) -> None:
    """A database built with a minimum of 41 days gives no rate to a 40-day record."""
    import json
    import shutil

    from travelcheck_api.app import create_app
    from travelcheck_api.settings import Settings

    db = tmp_path / "strict.duckdb"
    shutil.copy(fixture_db, db)
    con = duckdb.connect(str(db))
    [(raw,)] = con.execute("SELECT document FROM meta").fetchall()
    meta = json.loads(raw)
    meta["search"]["min_sample_days"] = 41
    con.execute("UPDATE meta SET document = ?", [json.dumps(meta)])
    con.close()
    with TestClient(create_app(Settings(database=db))) as strict:
        leg = get(strict, "DL7031").records[0].legs[0]
        assert leg.scheduled_days == 40
        assert leg.on_time_rate is None
        assert leg.small_sample is not None


# --- Review round 5 -----------------------------------------------------------------------


def test_the_compared_legs_are_among_the_records(client: TestClient) -> None:
    """DL7141 flies 12 legs and only the last meets DL7142: its record must be shown."""
    got = get(client, "DL7141,DL7142")
    nc = got.not_covered
    assert nc is not None
    assert (nc.first.dest, nc.first.dep_local_min) == ("ATL", 1020)
    assert nc.first in got.records[0].legs
    assert nc.second in got.records[1].legs
    assert (len(got.records[0].legs), got.records[0].total_legs) == (10, 12)


def test_matched_legs_come_before_others_in_the_records() -> None:
    from flight_pipeline.api_models import FlightRef
    from flight_pipeline.fallbacks import flight_record

    from travelcheck_api.lookup import shown_records

    legs = [
        flight_record(
            "DL1",
            "LIT",
            f"Z{k:02d}",
            60 * k,
            60 * k + 50,
            scheduled=40,
            on_time=30,
            cancelled=0,
            diverted=0,
            excluded=0,
        )
        for k in range(12)
    ]
    ref = FlightRef(airline="DL", number=1, in_data=True)
    shown = shown_records(ref, legs, [("LIT", "Z11"), ("LIT", "Z11"), ("LIT", "Z10")])
    assert [r.dest for r in shown.legs] == [f"Z{k:02d}" for k in (*range(8), 10, 11)]
    every = shown_records(ref, legs, [("LIT", f"Z{k:02d}") for k in range(12)])
    assert len(every.legs) == 10


def test_a_thin_itinerary_is_never_suggested(client: TestClient) -> None:
    """Review round 7: LIT-BOS has one rated itinerary and one of 10 days."""
    got = get(client, "DL7031,DL7032")
    assert [m.result.status for m in got.alternatives] == ["ok"]
    assert got.alternatives_total == 2  # the linked list still holds both

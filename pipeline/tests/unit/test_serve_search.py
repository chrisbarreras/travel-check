"""Pure parts of the search tables (specs/007-route-search data-model.md, research R3, R4)."""

from __future__ import annotations

import datetime as dt

import pytest

from flight_pipeline.serve_search import (
    FlightSlotRow,
    day_mask,
    flight_slot_row,
    mask_bytes,
    mask_count,
    mask_has,
    mask_offsets,
    period_days,
    search_row,
)
from flight_pipeline.showcase.models import MonthRate

from .showcase_factory import PERIOD, itinerary


def test_period_days_and_mask_size() -> None:
    assert period_days(PERIOD) == 365
    assert mask_bytes(365) == 46
    assert mask_bytes(8) == 1
    assert mask_bytes(9) == 2


def test_day_mask_bits() -> None:
    mask = day_mask([0, 1, 9, 364], 365)
    assert len(mask) == 46
    assert mask[0] == 0b0000_0011  # bit i of byte i // 8, least significant first
    assert mask[1] == 0b0000_0010
    assert mask_has(mask, 364)
    assert not mask_has(mask, 363)
    assert not mask_has(mask, 365)
    assert not mask_has(mask, -1)
    assert mask_count(mask) == 4
    assert mask_offsets(mask) == [0, 1, 9, 364]
    assert day_mask([3, 3], 365) == day_mask([3], 365)


@pytest.mark.parametrize("bad", [-1, 365])
def test_day_mask_rejects_days_outside_the_period(bad: int) -> None:
    with pytest.raises(ValueError, match="period"):
        day_mask([bad], 365)


def test_flight_slot_row() -> None:
    row = flight_slot_row("DL", 988, "S1", [0, 2, 4], scheduled_days=6, n_days=365)
    assert row == FlightSlotRow(
        airline="DL", number=988, slot_id="S1", days=3, share=0.5, day_mask=day_mask([0, 2, 4], 365)
    )
    with pytest.raises(ValueError, match="scheduled"):
        flight_slot_row("DL", 988, "S1", [0, 1, 2], scheduled_days=2, n_days=365)
    with pytest.raises(ValueError, match="no days"):
        flight_slot_row("DL", 988, "S1", [], scheduled_days=2, n_days=365)


def test_search_row_copies_the_document() -> None:
    months = [
        MonthRate(month="2024-07", status="ok", rate=0.75, paired_days=40, note_ids=[]),
        MonthRate(
            month="2024-08", status="insufficient_data", rate=None, paired_days=5, note_ids=["n1"]
        ),
        MonthRate(month="2024-09", status="no_flights", rate=None, paired_days=0, note_ids=[]),
    ]
    it = itinerary("LIT-ATL-LGA:DL0988+DL1497", "ATL", paired=40, feasible=30, monthly=months)
    row = search_row(it, "LIT-LGA", "SIN", "SOUT", 365)
    assert row.itinerary_id == it.itinerary_id
    assert (row.route_id, row.origin, row.hub, row.dest) == ("LIT-LGA", "LIT", "ATL", "LGA")
    assert (row.slot_in, row.slot_out) == ("SIN", "SOUT")
    assert (row.airline, row.airline_out) == ("UA", "UA")
    assert (row.dep_local_min, row.arr_local_min, row.layover_min) == (480, 840, 90)
    assert row.out_day_offset == 0
    assert (row.status, row.rate, row.paired_days, row.count_feasible) == ("ok", 0.75, 40, 30)
    assert row.month_keys == ["2024-07", "2024-08", "2024-09"]
    assert row.month_status == ["ok", "insufficient_data", "no_flights"]
    assert row.month_paired == [40, 5, 0]
    assert row.month_rate == [0.75, None, None]
    assert row.paired_mask == day_mask(range(40), 365)
    assert (row.not_counted, row.outside) == ([], [])
    with_days = search_row(it, "LIT-LGA", "SIN", "SOUT", 365, [41], [364])
    assert (with_days.not_counted, with_days.outside) == ([41], [364])


def test_search_row_insufficient_data() -> None:
    it = itinerary("X", "ATL", paired=10, feasible=9)
    thin = it.model_copy(
        update={
            "result": it.result.model_copy(update={"status": "insufficient_data", "rate": None})
        }
    )
    row = search_row(thin, "LIT-LGA", "A", "B", 365)
    assert (row.status, row.rate, row.paired_days, row.count_feasible) == (
        "insufficient_data",
        None,
        10,
        9,
    )


def test_period_days_counts_both_ends() -> None:
    period = PERIOD.model_copy(update={"start": dt.date(2024, 1, 1), "end": dt.date(2024, 1, 1)})
    assert period_days(period) == 1


def _schedule(dep: int, inbound: int, hub_arr: int, layover: int):  # type: ignore[no-untyped-def]
    from flight_pipeline.showcase.models import Schedule

    return Schedule(
        dep_local_min=dep,
        arr_local_min=0,
        layover_min=layover,
        travel_min=inbound + layover + 60,
        nonstop_median_min=None,
        nonstop_ratio=None,
        hub_arr_local_min=hub_arr,
        hub_dep_local_min=(hub_arr + layover) % 1440,
        inbound_min=inbound,
        outbound_min=60,
    )


@pytest.mark.parametrize(
    ("dep", "inbound", "hub_arr", "layover", "offset"),
    [
        (360, 120, 480, 60, 0),  # same clock zone, morning
        (360, 120, 600, 60, 0),  # hub two hours ahead
        (1320, 120, 1440 - 1440 + 60, 90, 1),  # leaves 22:00, arrives 01:00 next day
        (1260, 120, 1380, 420, 1),  # arrives 23:00, overnight layover
        (1380, 60, 1260, 60, 0),  # hub three hours behind: arrives 21:00 the same day
        (30, 60, 1410, 60, 0),  # origin two hours ahead: hub 23:30 the day before, then 00:30
    ],
)
def test_outbound_day_offset(
    dep: int, inbound: int, hub_arr: int, layover: int, offset: int
) -> None:
    from flight_pipeline.serve_search import outbound_day_offset

    assert outbound_day_offset(_schedule(dep, inbound, hub_arr, layover)) == offset


def test_outbound_day_offset_across_the_date_line() -> None:
    """specs/011 FR-009: UA200 leaves Guam at 07:10 and lands in Honolulu at 18:30 the day
    before, so the next flight there is dated the day before too. Honolulu's 20 hours behind
    look like 4 ahead on the clock."""
    from flight_pipeline.serve_search import date_line_days, outbound_day_offset
    from flight_pipeline.showcase.models import AirportInfo

    airports = [
        AirportInfo(code=code, name=code, city=code, lat=20.0, lon=lon)
        for code, lon in (("GUM", 144.8), ("SPN", 145.7), ("HNL", -157.9), ("LAX", -118.4))
    ]
    assert date_line_days("GUM", "HNL", airports) == -1
    assert date_line_days("HNL", "GUM", airports) == 1
    assert date_line_days("SPN", "GUM", airports) == 0
    assert date_line_days("LAX", "HNL", airports) == 0
    with pytest.raises(KeyError):
        date_line_days("GUM", "ZZZ", airports)
    # 440 minutes in the air: 21:10 UTC to 04:30 UTC.
    assert outbound_day_offset(_schedule(430, 440, 1110, 100), -1) == -1
    # Honolulu to Guam: 14:25, 8 hours, 18:25 the next day, then a flight at 20:00.
    assert outbound_day_offset(_schedule(865, 480, 1105, 95), 1) == 1
    it = itinerary("GUM-HNL-LAX:X", "HNL", paired=40, feasible=30)
    plain = search_row(it, "GUM-LAX", "A", "B", 365).out_day_offset
    assert search_row(it, "GUM-LAX", "A", "B", 365, date_line=-1).out_day_offset == plain - 1

"""Trips with two stops (specs/010-multi-stop contracts/api.md).

Three flight numbers find the covered trips that used them. Every count is precomputed on the
trip's own days; nothing here combines the rates of two connections (FR-004).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from itertools import permutations
from typing import Literal

from flight_pipeline.api_models import (
    MAX_LOOKUP_MATCHES,
    MAX_TWO_STOP_TRIPS,
    TWO_STOP_DEFINITION,
    FlightRecord,
    FlightRef,
    TwoStopLookup,
    TwoStopMatch,
    TwoStopParameters,
    TwoStopRoute,
    TwoStopTrip,
)
from flight_pipeline.fallbacks import PARAMETERS

from travelcheck_api.lookup import Day, day_rank, flight_records, parse_flights, shown_records
from travelcheck_api.store import Store, TripMatch

THREE_MESSAGE = "flights must be three flight numbers such as DL988,DL1497,DL520."


def parse_three(raw: str | None) -> list[tuple[str, int]]:
    return parse_flights(raw, (3,), THREE_MESSAGE)


def _parameters(store: Store) -> TwoStopParameters:
    assert store.meta.two_stop is not None  # checked when the database was opened
    return store.meta.two_stop


def trip_route(store: Store, route_id: str) -> TwoStopRoute:
    documents, total = store.two_stop_route(route_id, MAX_TWO_STOP_TRIPS)
    return TwoStopRoute(
        data_version=store.meta.data_version,
        period=store.meta.period,
        route_id=route_id,
        definition=TWO_STOP_DEFINITION,
        parameters=_parameters(store),
        trips=[TwoStopTrip.model_validate_json(d) for d in documents],
        total=total,
    )


def _wanted_legs(
    k: int, recorded: Sequence[Sequence[FlightRecord]], matches: Sequence[TwoStopMatch], leg: int
) -> list[tuple[str, str]]:
    """The legs of flight ``k`` the answer is about: the matched ones or, without a match,
    those that meet a leg of another of the flights."""
    if matches:
        return [(m.trip.legs[leg].origin, m.trip.legs[leg].dest) for m in matches]
    others = [r for j, legs in enumerate(recorded) if j != k for r in legs]
    arrivals, departures = {r.dest for r in others}, {r.origin for r in others}
    return [(r.origin, r.dest) for r in recorded[k] if r.origin in arrivals or r.dest in departures]


def trip_lookup(
    store: Store, flights: list[tuple[str, int]], date: dt.date | None
) -> TwoStopLookup:
    """The covered trips that used the three numbers, in the asked order or, when there is
    none (with a date: none that flew under them that day), in another order."""
    meta = store.meta
    day = None if date is None else Day.of(date, meta.period.start, meta.period.end)
    index = None if day is None else day.index
    refs = [FlightRef(airline=a, number=n, in_data=store.in_data(a, n)) for a, n in flights]
    slots = [store.two_stop_slots(a, n) for a, n in flights]
    order: tuple[int, ...] = (0, 1, 2)
    found: list[TripMatch] = []
    best = day_rank([])
    for candidate in permutations(range(3)):  # the asked order comes first and wins a tie
        trips = store.two_stop_trips([slots[k] for k in candidate], index)
        rank = day_rank((m.numbers, m.on_date) for m in trips)
        if rank < best:
            found, order, best = trips, candidate, rank
        if found and (index is None or best == 0):
            break

    outcome: Literal["found", "number_not_in_data", "no_covered_trip", "not_on_date"]
    if found:
        outcome = "found"
        if index is not None:
            # As for one stop: the trips whose flights had these numbers that day; if none
            # did, every match, each saying so.
            found = [m for m in found if m.numbers] or found
            if all(m.on_date == "not_connected" for m in found):
                outcome = "not_on_date"
    elif all(r.in_data for r in refs):
        outcome = "no_covered_trip"
    else:
        outcome = "number_not_in_data"
    matches = [
        TwoStopMatch(
            trip=TwoStopTrip.model_validate_json(m.document),
            number_shares=list(m.shares),
            on_date=m.on_date,
            numbers_on_date=None if index is None else m.numbers,
        )
        for m in found[:MAX_LOOKUP_MATCHES]
    ]
    codes = [r.code() for r in refs]
    flown = [codes[k] for k in order]
    recorded = [flight_records(store, r, meta.search or PARAMETERS) for r in refs]
    return TwoStopLookup(
        data_version=meta.data_version,
        period=meta.period,
        definition=TWO_STOP_DEFINITION,
        parameters=_parameters(store),
        flights=refs,
        date=date,
        date_in_period=None if day is None else index is not None,
        history_month=None if day is None else day.month,
        outcome=outcome,
        travel_order=None if flown == codes else flown,
        matches=matches,
        total_matches=len(found),
        records=[
            shown_records(r, recorded[k], _wanted_legs(k, recorded, matches, order.index(k)))
            for k, r in enumerate(refs)
        ],
    )

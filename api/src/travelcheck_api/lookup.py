"""Flight-number lookup (specs/007-route-search contracts/api.md, research R5).

The page sends one or two normalized flight numbers in travel order and an optional date
(the departure date of the first flight, decision D12). Every number in the answer comes
from the precomputed search tables, which copy each itinerary's route document.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from flight_pipeline.api_models import (
    MAX_LOOKUP_MATCHES,
    FlightRef,
    Lookup,
    LookupMatch,
    LookupOutcome,
    MatchedLeg,
    match_order_key,
)
from flight_pipeline.serve import ServeMeta
from flight_pipeline.serve_search import mask_has
from flight_pipeline.showcase.models import MonthRate, Rate

_FLIGHT = re.compile(r"^([A-Z0-9]{2})0*([1-9][0-9]{0,3})$")
_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
FLIGHTS_MESSAGE = "flights must be one or two flight numbers such as DL988 or DL988,DL1497."
DATE_MESSAGE = "date must be a date such as 2025-03-14."

Role = Literal["inbound", "outbound"]


class LookupError_(ValueError):
    """A parameter that cannot be read; the message is the API's."""


def parse_flights(raw: str | None) -> list[tuple[str, int]]:
    if raw is None:
        raise LookupError_(FLIGHTS_MESSAGE)
    parts = [p.strip().upper().replace(" ", "") for p in raw.split(",")]
    if not 1 <= len(parts) <= 2:
        raise LookupError_(FLIGHTS_MESSAGE)
    out: list[tuple[str, int]] = []
    for part in parts:
        m = _FLIGHT.fullmatch(part)
        if m is None:
            raise LookupError_(FLIGHTS_MESSAGE)
        out.append((m.group(1), int(m.group(2))))
    return out


def parse_date(raw: str | None) -> dt.date | None:
    if raw is None or raw == "":
        return None
    m = _DATE.fullmatch(raw)
    if m is None:
        raise LookupError_(DATE_MESSAGE)
    try:
        date = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError as exc:
        raise LookupError_(DATE_MESSAGE) from exc
    if not 2000 <= date.year <= 2100:
        raise LookupError_(DATE_MESSAGE)
    return date


def history_month(date: dt.date, start: dt.date, end: dt.date) -> str:
    """The month of the period with the same calendar month as ``date`` (FR-010)."""
    year = start.year if date.month >= start.month or start.year == end.year else end.year
    return f"{year:04d}-{date.month:02d}"


class Slot(Protocol):
    @property
    def slot_id(self) -> str: ...
    @property
    def share(self) -> float: ...
    @property
    def day_mask(self) -> bytes: ...


class SearchStore(Protocol):
    meta: ServeMeta

    def in_data(self, airline: str, number: int) -> bool: ...
    def slots_for(self, airline: str, number: int) -> Sequence[Slot]: ...
    def itineraries_on(self, column: str, slot_ids: list[str]) -> list[dict[str, Any]]: ...


@dataclass(frozen=True)
class Day:
    """The date's place in the period: ``index`` when inside it, else ``month``."""

    date: dt.date
    index: int | None
    month: str | None


def _rate(row: dict[str, Any]) -> Rate:
    return Rate(
        status=row["status"],
        rate=row["rate"],
        paired_days=row["paired_days"],
        count_feasible=row["count_feasible"],
        definition="connection_feasibility",
    )


def _month(row: dict[str, Any], key: str) -> MonthRate:
    keys: list[str] = list(row["month_keys"])
    if key not in keys:
        return MonthRate(month=key, status="no_flights", rate=None, paired_days=0, note_ids=[])
    k = keys.index(key)
    return MonthRate(
        month=key,
        status=row["month_status"][k],
        rate=row["month_rate"][k],
        paired_days=row["month_paired"][k],
        note_ids=[],
    )


def _connected(row: dict[str, Any], day: int) -> bool:
    return mask_has(bytes(row["paired_mask"]), day)


@dataclass
class Candidate:
    row: dict[str, Any]
    legs: list[MatchedLeg]
    # The connection's departure day when the number flew on the asked date, else None.
    on_day: int | None = None


def _code(airline: str, number: int) -> str:
    return f"{airline}{number}"


def _pair(
    store: SearchStore,
    first: tuple[str, int],
    second: tuple[str, int],
    day: int | None,
) -> tuple[list[Candidate], list[Candidate]]:
    """Itineraries whose inbound slot carried ``first`` and outbound slot ``second``: all of
    them, and (with a day) those whose numbers flew that day and that connected that day."""
    ins = {s.slot_id: s for s in store.slots_for(*first)}
    outs = {s.slot_id: s for s in store.slots_for(*second)}
    found: list[Candidate] = []
    on_day: list[Candidate] = []
    for row in store.itineraries_on("slot_in", sorted(ins)):
        s_out = outs.get(row["slot_out"])
        if s_out is None:
            continue
        s_in = ins[row["slot_in"]]
        c = Candidate(
            row,
            [
                MatchedLeg(role="inbound", flight_number=_code(*first), share_of_days=s_in.share),
                MatchedLeg(
                    role="outbound", flight_number=_code(*second), share_of_days=s_out.share
                ),
            ],
        )
        found.append(c)
        if day is not None:
            flew = mask_has(s_in.day_mask, day) and (
                mask_has(s_out.day_mask, day) or mask_has(s_out.day_mask, day + 1)
            )
            if flew and _connected(row, day):
                c.on_day = day
                on_day.append(c)
    return found, on_day


def _single(
    store: SearchStore, flight: tuple[str, int], day: int | None
) -> tuple[list[Candidate], list[Candidate]]:
    """Itineraries that used ``flight`` in either role, and (with a day) those where it flew
    that day and the itinerary connected (an outbound flight belongs to a connection that
    left that day or the day before)."""
    slots = {s.slot_id: s for s in store.slots_for(*flight)}
    found: list[Candidate] = []
    on_day: list[Candidate] = []
    seen: set[str] = set()
    for role, column in (("inbound", "slot_in"), ("outbound", "slot_out")):
        for row in store.itineraries_on(column, sorted(slots)):
            if row["itinerary_id"] in seen:
                continue
            seen.add(row["itinerary_id"])
            slot = slots[row[column]]
            leg = MatchedLeg(role=role, flight_number=_code(*flight), share_of_days=slot.share)  # pyright: ignore[reportArgumentType]
            c = Candidate(row, [leg])
            found.append(c)
            if day is not None and mask_has(slot.day_mask, day):
                starts = [day] if role == "inbound" else [day, day - 1]
                hit = next((d for d in starts if d >= 0 and _connected(row, d)), None)
                if hit is not None:
                    c.on_day = hit
                    on_day.append(c)
    return found, on_day


def _match(c: Candidate, day: Day | None, *, connected: bool | None) -> LookupMatch:
    r = c.row
    return LookupMatch(
        route_id=r["route_id"],
        itinerary_id=r["itinerary_id"],
        origin=r["origin"],
        hub=r["hub"],
        dest=r["dest"],
        airline=r["airline"],
        airline_out=r["airline_out"],
        dep_local_min=r["dep_local_min"],
        arr_local_min=r["arr_local_min"],
        layover_min=r["layover_min"],
        result=_rate(r),
        legs=c.legs,
        connected_on_date=connected if day is not None and day.index is not None else None,
        month=_month(r, day.month) if day is not None and day.month is not None else None,
    )


def _ordered(
    cs: Sequence[Candidate], day: Day | None, connected: Callable[[Candidate], bool]
) -> list[LookupMatch]:
    ms = [_match(c, day, connected=connected(c)) for c in cs]
    return sorted(ms, key=match_order_key)


def lookup(store: SearchStore, flights: list[tuple[str, int]], date: dt.date | None) -> Lookup:
    meta = store.meta
    start, end = meta.period.start, meta.period.end
    day: Day | None = None
    if date is not None:
        inside = start <= date <= end
        day = Day(
            date=date,
            index=(date - start).days if inside else None,
            month=None if inside else history_month(date, start, end),
        )
    index = day.index if day is not None else None
    refs = [FlightRef(airline=a, number=n, in_data=store.in_data(a, n)) for a, n in flights]

    swapped = False
    if len(flights) == 2:
        found, on_day = _pair(store, flights[0], flights[1], index)
        if not found:
            found, on_day = _pair(store, flights[1], flights[0], index)
            swapped = bool(found)
    else:
        found, on_day = _single(store, flights[0], index)

    outcome: LookupOutcome
    using: list[LookupMatch] = []
    if found:
        if index is not None and not on_day:
            outcome, chosen = "not_on_date", found
        else:
            outcome, chosen = "found", (on_day if index is not None else found)
        matches = _ordered(chosen, day, lambda c: c.on_day is not None)
    else:
        matches = []
        if not all(r.in_data for r in refs):
            outcome = "number_not_in_data"
        else:
            outcome = "no_covered_connection"
            if len(flights) == 2:
                either: dict[str, Candidate] = {}
                for f in flights:
                    for c in _single(store, f, index)[0]:
                        either.setdefault(c.row["itinerary_id"], c)
                using = _ordered(
                    list(either.values()),
                    day,
                    lambda c: (
                        index is not None
                        and any(_connected(c.row, d) for d in (index, index - 1) if d >= 0)
                    ),
                )[:MAX_LOOKUP_MATCHES]

    return Lookup(
        data_version=meta.data_version,
        period=meta.period,
        flights=refs,
        date=date,
        date_in_period=None if day is None else day.index is not None,
        history_month=None if day is None else day.month,
        outcome=outcome,
        swapped=swapped,
        matches=matches[:MAX_LOOKUP_MATCHES],
        total_matches=len(matches),
        using_either=using,
    )

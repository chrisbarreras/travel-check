"""Flight-number lookup (specs/007-route-search contracts/api.md, research R5).

The page sends one or two normalized flight numbers in travel order and an optional date
(the departure date of the first flight, decision D12). Every number in the answer comes
from the precomputed search tables, which copy each itinerary's route document.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol, cast

from flight_pipeline.api_models import (
    MAX_LOOKUP_MATCHES,
    FlightRecord,
    FlightRecords,
    FlightRef,
    HubPool,
    LayoverBand,
    Lookup,
    LookupMatch,
    LookupOutcome,
    MatchedLeg,
    SearchParameters,
    TimeOfDay,
    TripDay,
    UncoveredPair,
)
from flight_pipeline.fallbacks import (
    PARAMETERS,
    PoolLookup,
    flight_record,
    hub_pool,
    not_covered_from_legs,
    small_sample,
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


def parse_flights(
    raw: str | None, counts: Sequence[int] = (1, 2), message: str = FLIGHTS_MESSAGE
) -> list[tuple[str, int]]:
    if raw is None:
        raise LookupError_(message)
    parts = [p.strip().upper().replace(" ", "") for p in raw.split(",")]
    if len(parts) not in counts:
        raise LookupError_(message)
    out: list[tuple[str, int]] = []
    for part in parts:
        m = _FLIGHT.fullmatch(part)
        if m is None:
            raise LookupError_(message)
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
    def keys_on(self, column: str, slot_ids: list[str]) -> list[dict[str, Any]]: ...
    def itineraries(self, ids: list[str]) -> list[dict[str, Any]]: ...
    def itineraries_on(self, column: str, slot_ids: list[str]) -> list[dict[str, Any]]: ...


class RecordStore(Protocol):
    def records_for(self, airline: str, number: int) -> list[tuple[Any, ...]]: ...


class FallbackStore(SearchStore, RecordStore, Protocol):
    """The reads of specs/008-coverage-fallbacks."""

    def pool_for(self, hub: str, band: str, time_of_day: str) -> tuple[int, int, int]: ...
    def connecting_airports(self) -> list[str]: ...
    def route_rows(
        self, route_id: str, limit: int | None = None, *, rated: bool = False
    ) -> tuple[list[dict[str, Any]], int]: ...
    def usual_numbers(self, slot_ids: list[str]) -> dict[str, tuple[str, int, float, bytes]]: ...


class _Cached:
    """One lookup's reads, each asked of the database once: a number's slots, and the
    itineraries' keys on a set of slots in one role (review round 1: a pair that forms no
    connection reads each number up to three times)."""

    def __init__(self, store: SearchStore) -> None:
        self.meta = store.meta
        self._store = store
        self._slots: dict[tuple[str, int], Sequence[Slot]] = {}
        self._rows: dict[tuple[str, ...], list[dict[str, Any]]] = {}

    def in_data(self, airline: str, number: int) -> bool:
        return self._store.in_data(airline, number)

    def slots_for(self, airline: str, number: int) -> Sequence[Slot]:
        key = (airline, number)
        if key not in self._slots:
            self._slots[key] = self._store.slots_for(airline, number)
        return self._slots[key]

    def keys_on(self, column: str, slot_ids: list[str]) -> list[dict[str, Any]]:
        key = (column, *sorted(slot_ids))
        if key not in self._rows:
            self._rows[key] = self._store.keys_on(column, sorted(slot_ids))
        return self._rows[key]

    def itineraries(self, ids: list[str]) -> list[dict[str, Any]]:
        return self._store.itineraries(ids)

    def itineraries_on(self, column: str, slot_ids: list[str]) -> list[dict[str, Any]]:
        return self._store.itineraries_on(column, sorted(slot_ids))


@dataclass(frozen=True)
class Day:
    """The date's place in the period: ``index`` when inside it, else ``month``."""

    date: dt.date
    index: int | None
    month: str | None

    @classmethod
    def of(cls, date: dt.date, start: dt.date, end: dt.date) -> Day:
        inside = start <= date <= end
        return cls(
            date=date,
            index=(date - start).days if inside else None,
            month=None if inside else history_month(date, start, end),
        )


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


def _on_date(row: dict[str, Any], day: int, n_days: int) -> TripDay:
    """What is known about the trip whose first flight is dated ``day`` (FR-009). That day can
    be outside the period although the asked flight's is inside: the day before for an
    overnight connection, the day after for one across the date line."""
    if not 0 <= day < n_days or day in row["outside"]:
        return "outside_data"
    if mask_has(bytes(row["paired_mask"]), day):
        return "connected"
    return "not_counted" if day in row["not_counted"] else "not_connected"


@dataclass
class Candidate:
    """An itinerary that used the asked numbers, and, with a date, what happened that day."""

    row: dict[str, Any]
    legs: list[MatchedLeg]
    # With a date in the period: the asked numbers flew on the itinerary's flights that day,
    # and what is known about the itinerary that day.
    numbers_on_date: bool = False
    on_date: TripDay | None = None


def _period_days(store: SearchStore) -> int:
    return (store.meta.period.end - store.meta.period.start).days + 1


def _code(airline: str, number: int) -> str:
    return f"{airline}{number}"


def day_rank(found: Iterable[tuple[bool, TripDay | None]]) -> int:
    """How well one order of the asked numbers answers for a date (lower is better), from each
    match's "had these numbers that day" and state: a trip that flew under them and was
    scheduled to connect, or may have been; one that flew under them; any trip of the year;
    none. Many numbers are covered in both orders in different seasons, so the asked order
    only wins a tie (specs/011 review round 6)."""
    states = list(found)
    if any(numbers and state != "not_connected" for numbers, state in states):
        return 0
    if any(numbers for numbers, _ in states):
        return 1
    return 2 if states else 3


def _pair(
    store: SearchStore,
    first: tuple[str, int],
    second: tuple[str, int],
    day: int | None,
) -> list[Candidate]:
    """Itineraries whose inbound slot carried ``first`` and outbound slot ``second``. With a
    day (the inbound flight's date), each says whether both numbers flew that day (the
    outbound on its own day, ``out_day_offset`` later) and whether the itinerary connected."""
    ins = {s.slot_id: s for s in store.slots_for(*first)}
    outs = {s.slot_id: s for s in store.slots_for(*second)}
    n_days = _period_days(store)
    ids = [
        k["itinerary_id"] for k in store.keys_on("slot_in", sorted(ins)) if k["slot_out"] in outs
    ]
    found: list[Candidate] = []
    for row in store.itineraries(sorted(ids)):
        s_in, s_out = ins[row["slot_in"]], outs[row["slot_out"]]
        c = Candidate(
            row,
            [
                MatchedLeg(role="inbound", flight_number=_code(*first), share_of_days=s_in.share),
                MatchedLeg(
                    role="outbound", flight_number=_code(*second), share_of_days=s_out.share
                ),
            ],
        )
        if day is not None:
            out_day = day + int(row["out_day_offset"])
            # A flight dated outside the period says nothing about its number.
            c.numbers_on_date = mask_has(s_in.day_mask, day) and (
                not 0 <= out_day < n_days or mask_has(s_out.day_mask, out_day)
            )
            c.on_date = _on_date(row, day, n_days)
        found.append(c)
    return found


def _keep_better(found: dict[str, Candidate], c: Candidate) -> None:
    """Add ``c``, unless its itinerary is there already and answers at least as well. One number
    can fly an itinerary's first flight in one season and its second in another: with a date,
    the flight it flew that day counts; without one, or on a tie, the one it flew on the larger
    share of days (specs/011 review round 7)."""

    def key(x: Candidate) -> tuple[int, float]:
        return day_rank([(x.numbers_on_date, x.on_date)]), -x.legs[0].share_of_days

    known = found.get(c.row["itinerary_id"])
    if known is None or key(c) < key(known):
        found[c.row["itinerary_id"]] = c


def _best_using(store: SearchStore, flights: Sequence[tuple[str, int]]) -> list[dict[str, Any]]:
    """The itineraries that used either flight in either role, the first
    ``MAX_LOOKUP_MATCHES`` in feasibility order: ranked by their keys alone, so a number on
    hundreds of itineraries reads only the rows it shows."""
    keys: dict[str, dict[str, Any]] = {}
    for flight in flights:
        slots = sorted(s.slot_id for s in store.slots_for(*flight))
        for column in ("slot_in", "slot_out"):
            for k in store.keys_on(column, slots):
                keys.setdefault(k["itinerary_id"], k)
    best = sorted(keys.values(), key=_rank)[:MAX_LOOKUP_MATCHES]
    return store.itineraries(sorted(k["itinerary_id"] for k in best))


def _single(
    store: SearchStore,
    flight: tuple[str, int],
    day: int | None,
    rows: list[dict[str, Any]] | None = None,
) -> list[Candidate]:
    """Itineraries that used ``flight`` in either role. With a day (that flight's own date),
    the connection it belongs to left that day for an inbound flight, or ``out_day_offset``
    days earlier for an outbound one. With ``rows``, only those itineraries."""
    n_days = _period_days(store)
    slots = {s.slot_id: s for s in store.slots_for(*flight)}
    found: dict[str, Candidate] = {}
    for role, column in (("inbound", "slot_in"), ("outbound", "slot_out")):
        of_role = (
            store.itineraries_on(column, sorted(slots))
            if rows is None
            else [r for r in rows if r[column] in slots]
        )
        for row in of_role:
            slot = slots[row[column]]
            leg = MatchedLeg(role=role, flight_number=_code(*flight), share_of_days=slot.share)  # pyright: ignore[reportArgumentType]
            c = Candidate(row, [leg])
            if day is not None:
                c.numbers_on_date = mask_has(slot.day_mask, day)
                start = day if role == "inbound" else day - int(row["out_day_offset"])
                c.on_date = _on_date(row, start, n_days)
            _keep_better(found, c)
    return list(found.values())


def _match(c: Candidate, day: Day | None, params: SearchParameters) -> LookupMatch:
    r = c.row
    dated = day is not None and day.index is not None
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
        on_date=c.on_date if dated else None,
        numbers_on_date=c.numbers_on_date if dated else None,
        month=_month(r, day.month) if day is not None and day.month is not None else None,
        small_sample=(
            small_sample(int(r["count_feasible"]), int(r["paired_days"]), params)
            if r["status"] == "insufficient_data"
            else None
        ),
    )


def _rank(row: dict[str, Any]) -> tuple[int, float, int, str]:
    """``match_order_key`` on a stored row, before any model is built."""
    rate = row["rate"]
    return (
        1 if rate is None else 0,
        -(rate if rate is not None else 0.0),
        -row["paired_days"],
        row["itinerary_id"],
    )


def _ordered(
    cs: Sequence[Candidate], day: Day | None, params: SearchParameters
) -> list[LookupMatch]:
    """The first ``MAX_LOOKUP_MATCHES`` in feasibility order: rows are sorted first, so a
    number on many itineraries builds only the models it returns (review round 1)."""
    top = sorted(cs, key=lambda c: _rank(c.row))[:MAX_LOOKUP_MATCHES]
    return [_match(c, day, params) for c in top]


def flight_records(
    store: RecordStore, ref: FlightRef, params: SearchParameters
) -> list[FlightRecord]:
    """A flight number's own record on every leg it flew (specs/008 US2)."""
    code = ref.code()
    return [
        flight_record(
            code,
            str(o),
            str(d),
            int(dep),
            int(arr),
            scheduled=int(s),
            on_time=int(ot),
            cancelled=int(c),
            diverted=int(dv),
            excluded=int(e),
            params=params,
        )
        for o, d, s, ot, c, dv, e, dep, arr in store.records_for(ref.airline, ref.number)
    ]


MAX_RECORD_LEGS = 10


def shown_records(
    ref: FlightRef, legs: Sequence[FlightRecord], wanted: Sequence[tuple[str, str]]
) -> FlightRecords:
    """At most 10 of a number's legs, ordered by usual departure. The legs the answer is
    about (``wanted``, as origin and destination, the most important first) always come
    before the others, which fill the rest from the earliest (review round 5)."""
    by_departure = sorted(legs, key=lambda r: (r.dep_local_min, r.origin, r.dest))
    rank = {pair: k for k, pair in reversed(list(enumerate(wanted)))}
    chosen = sorted(by_departure, key=lambda r: rank.get((r.origin, r.dest), len(wanted)))
    keep = {(r.origin, r.dest) for r in chosen[:MAX_RECORD_LEGS]}
    shown = [r for r in by_departure if (r.origin, r.dest) in keep]
    return FlightRecords(flight=ref, legs=shown, total_legs=len(legs))


def _wanted_legs(
    ref: FlightRef, nc: UncoveredPair | None, matches: Sequence[LookupMatch]
) -> list[tuple[str, str]]:
    """The legs of ``ref`` the answer names: the compared ones, then the matched ones."""
    code = ref.code()
    compared = [] if nc is None else [nc.first, nc.second]
    out = [(r.origin, r.dest) for r in compared if r.flight_number == code]
    for m in matches:
        for leg in m.legs:
            if leg.flight_number == code:
                inbound = leg.role == "inbound"
                out.append((m.origin, m.hub) if inbound else (m.hub, m.dest))
    return out


def _pool(store: FallbackStore, params: SearchParameters) -> PoolLookup:
    def lookup_pool(hub: str, band_: LayoverBand, tod: TimeOfDay) -> HubPool:
        n, paired, feasible = store.pool_for(hub, band_, tod)
        return hub_pool(
            hub, band_, tod, itineraries=n, paired=paired, feasible=feasible, params=params
        )

    return lookup_pool


def _not_covered(
    store: FallbackStore,
    first: list[FlightRecord],
    second: list[FlightRecord],
    params: SearchParameters,
) -> tuple[UncoveredPair, bool]:
    """The reason, from every leg of both numbers (research R4, review round 2), and whether
    its legs are in reverse of the asked order. ``params`` are the published ones: the
    builder's limits and partner pairs."""
    return not_covered_from_legs(
        first, second, store.connecting_airports(), _pool(store, params), params
    )


def _alternatives(
    store: FallbackStore, nc: UncoveredPair, day: Day | None, params: SearchParameters
) -> tuple[list[LookupMatch], int]:
    """Up to 5 covered itineraries from the first flight's origin to the second flight's
    destination, each with its usual numbers (decision D23). Only itineraries with a rate:
    a small sample never qualifies a suggestion (constitution I). The total counts all."""
    if nc.first.origin == nc.second.dest:
        return [], 0
    rows, total = store.route_rows(f"{nc.first.origin}-{nc.second.dest}", limit=5, rated=True)
    usual = store.usual_numbers(
        sorted({r["slot_in"] for r in rows} | {r["slot_out"] for r in rows})
    )
    out: list[Candidate] = []
    for row in rows:
        legs: list[MatchedLeg] = []
        roles: tuple[tuple[Role, str], ...] = (("inbound", "slot_in"), ("outbound", "slot_out"))
        for role, column in roles:
            got = usual.get(row[column])
            if got is None:
                break
            airline, number, share, _ = got
            legs.append(
                MatchedLeg(role=role, flight_number=_code(airline, number), share_of_days=share)
            )
        if len(legs) != 2:
            continue
        out.append(Candidate(row, legs))
    # No statements about the day for flights nobody asked about (review round 2): an
    # alternative carries its month history outside the period, and nothing inside it.
    matches = _ordered(out, day, params)
    return [m.model_copy(update={"on_date": None, "numbers_on_date": None}) for m in matches], total


def lookup(store: SearchStore, flights: list[tuple[str, int]], date: dt.date | None) -> Lookup:
    meta = store.meta
    day = None if date is None else Day.of(date, meta.period.start, meta.period.end)
    index = day.index if day is not None else None
    raw = cast("FallbackStore", store)
    store = _Cached(store)
    refs = [FlightRef(airline=a, number=n, in_data=store.in_data(a, n)) for a, n in flights]
    params = meta.search or PARAMETERS  # published with the data
    recorded = [flight_records(raw, r, params) for r in refs]
    nc: UncoveredPair | None = None
    alternatives: list[LookupMatch] = []
    alternatives_total = 0

    swapped = False
    if len(flights) == 2:
        found = _pair(store, flights[0], flights[1], index)
        asked = day_rank((c.numbers_on_date, c.on_date) for c in found)
        if not found or (index is not None and asked > 0):
            other = _pair(store, flights[1], flights[0], index)
            if day_rank((c.numbers_on_date, c.on_date) for c in other) < asked:
                found, swapped = other, True
    else:
        found = _single(store, flights[0], index)

    outcome: LookupOutcome
    using: list[LookupMatch] = []
    if found:
        # With a date: the itineraries whose flights carried the asked numbers that day; if
        # none did, every match, each saying so. Found unless none was scheduled to connect.
        chosen = found
        if index is not None:
            chosen = [c for c in found if c.numbers_on_date] or found
            off = all(c.on_date == "not_connected" for c in chosen)
            outcome = "not_on_date" if off else "found"
        else:
            outcome = "found"
        matches = _ordered(chosen, day, params)
        total = len(chosen)
    else:
        matches = []
        total = 0
        if not all(r.in_data for r in refs):
            outcome = "number_not_in_data"
        else:
            outcome = "no_covered_connection"
            if len(flights) == 2:
                either: dict[str, Candidate] = {}
                rows = _best_using(store, flights)
                for f in flights:
                    for c in _single(store, f, index, rows):
                        _keep_better(either, c)
                using = _ordered(list(either.values()), day, params)
                nc, swapped = _not_covered(raw, recorded[0], recorded[1], params)
                alternatives, alternatives_total = _alternatives(raw, nc, day, params)

    return Lookup(
        data_version=meta.data_version,
        period=meta.period,
        flights=refs,
        date=date,
        date_in_period=None if day is None else day.index is not None,
        history_month=None if day is None else day.month,
        outcome=outcome,
        swapped=swapped,
        matches=matches,
        total_matches=total,
        using_either=using,
        records=[
            shown_records(r, legs, _wanted_legs(r, nc, [*matches, *using]))
            for r, legs in zip(refs, recorded, strict=True)
        ],
        not_covered=nc,
        alternatives=alternatives,
        alternatives_total=alternatives_total,
    )

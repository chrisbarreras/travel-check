"""Coverage fallbacks (specs/008-coverage-fallbacks research R1-R4): small-sample counts,
layover bands, each flight's own record, hub pools and the reason two flights form no
covered itinerary. Pure functions over stored counts; the search step and the API share
them.

The parameters are constants here, published with the data in ``meta.search`` (decision
D24): putting them in ``config/phase1.toml`` would change the data version of every number.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence

from flight_pipeline.api_models import (
    FlightRecord,
    HubPool,
    LayoverBand,
    NotCoveredReason,
    SearchParameters,
    SmallSample,
    TimeOfDay,
    UncoveredPair,
)
from flight_pipeline.config import Config

# Defaults for code that has no configuration at hand; the published data carries its own.
PARAMETERS = SearchParameters(
    small_sample_floor=5,
    min_sample_days=30,
    on_time_minutes=15,
    pool_min_itineraries=3,
    pool_min_days=30,
    layover_bands=["lt45", "45_59", "60_89", "90_119", "ge120"],
    min_connection_min=30,
    max_layover_min=240,
    min_connection_partner_min=45,
    partners=[["AA", "AS"]],
    min_connection_by_hub={},
)


def parameters_for(cfg: Config) -> SearchParameters:
    """The published parameters, from the configuration: ``[search]``, and the itinerary
    builder's own limits, partner pairs and minimum sample, so the reasons and the rates
    follow the same rules as the built itineraries (specs/008, review rounds 1 and 3)."""
    rules = cfg.itineraries
    return PARAMETERS.model_copy(
        update={
            "small_sample_floor": cfg.search.small_sample_floor,
            "on_time_minutes": cfg.search.on_time_minutes,
            "pool_min_itineraries": cfg.search.pool_min_itineraries,
            "pool_min_days": cfg.search.pool_min_days,
            "min_sample_days": cfg.feasibility.min_sample_days,
            "min_connection_min": rules.min_connection_default_min,
            "min_connection_partner_min": rules.min_connection_partner_min,
            "max_layover_min": rules.max_layover_min,
            "partners": [sorted(p) for p in rules.partners],
            "min_connection_by_hub": dict(rules.min_connection_by_hub),
        }
    )


def paired(a: str, b: str, params: SearchParameters) -> tuple[bool, bool]:
    """(may connect, as partners): the same marketing airline, or a listed partner pair."""
    if a == b:
        return True, False
    partner = sorted([a, b]) in [sorted(p) for p in params.partners]
    return partner, partner


_Z = 1.959964  # 95%
_EPS = 1e-9


def wilson_tenths(count: int, days: int) -> tuple[int, int]:
    """The 95% Wilson score interval for ``count`` of ``days``, as whole tenths: the low end
    floored and the high end ceiled (shared/test-cases/small-sample.json)."""
    p = count / days
    denom = 1 + _Z * _Z / days
    centre = (p + _Z * _Z / (2 * days)) / denom
    half = _Z * math.sqrt(p * (1 - p) / days + _Z * _Z / (4 * days * days)) / denom
    low, high = max(0.0, centre - half), min(1.0, centre + half)
    return math.floor(low * 10 + _EPS), math.ceil(high * 10 - _EPS)


def small_sample(
    count: int, days: int, params: SearchParameters = PARAMETERS
) -> SmallSample | None:
    """Counts with a range from the floor up to the minimum sample; None outside it."""
    if not params.small_sample_floor <= days < params.min_sample_days:
        return None
    low, high = wilson_tenths(count, days)
    return SmallSample(observed_days=days, count=count, low_tenths=low, high_tenths=high)


def band(layover_min: int) -> LayoverBand:
    if layover_min < 45:
        return "lt45"
    if layover_min < 60:
        return "45_59"
    if layover_min < 90:
        return "60_89"
    if layover_min < 120:
        return "90_119"
    return "ge120"


def time_of_day(local_min: int) -> TimeOfDay:
    """Morning before 12:00, afternoon 12:00-17:59, evening 18:00 or later (feature 007)."""
    if local_min < 12 * 60:
        return "morning"
    if local_min < 18 * 60:
        return "afternoon"
    return "evening"


def flight_record(
    flight_number: str,
    origin: str,
    dest: str,
    dep_local_min: int,
    arr_local_min: int,
    *,
    scheduled: int,
    on_time: int,
    cancelled: int,
    diverted: int,
    excluded: int,
    params: SearchParameters = PARAMETERS,
) -> FlightRecord:
    counted = scheduled - excluded
    ok = counted >= params.min_sample_days
    return FlightRecord(
        flight_number=flight_number,
        origin=origin,
        dest=dest,
        dep_local_min=dep_local_min,
        arr_local_min=arr_local_min,
        scheduled_days=scheduled,
        on_time=on_time,
        cancelled=cancelled,
        diverted=diverted,
        excluded=excluded,
        status="ok" if ok else "insufficient_data",
        on_time_rate=on_time / counted if ok else None,
        small_sample=None if ok or counted <= 0 else small_sample(on_time, counted, params),
    )


def usual_leg(legs: Sequence[FlightRecord]) -> FlightRecord:
    """The leg flown on the most days; ties to the earliest usual departure."""
    return min(legs, key=lambda r: (-r.scheduled_days, r.dep_local_min, r.origin, r.dest))


def pool_rows(
    rows: Iterable[tuple[str, int, int, int, int]],
) -> list[tuple[str, str, str, int, int, int]]:
    """(hub, layover, hub arrival, paired, feasible) per itinerary → (hub, band, time of day,
    itineraries, paired, feasible), pooling itineraries with paired days."""
    pools: dict[tuple[str, str, str], list[int]] = {}
    for hub, layover, hub_arr, paired, feasible in rows:
        if paired <= 0:
            continue
        acc = pools.setdefault((hub, band(layover), time_of_day(hub_arr)), [0, 0, 0])
        acc[0] += 1
        acc[1] += paired
        acc[2] += feasible
    return [(h, b, t, n, p, f) for (h, b, t), (n, p, f) in sorted(pools.items())]


def hub_pool(
    hub: str,
    band_: LayoverBand,
    tod: TimeOfDay,
    *,
    itineraries: int,
    paired: int,
    feasible: int,
    params: SearchParameters = PARAMETERS,
) -> HubPool:
    ok = itineraries >= params.pool_min_itineraries and paired >= params.pool_min_days
    return HubPool(
        hub=hub,
        band=band_,
        time_of_day=tod,
        itineraries=itineraries,
        paired_days=paired,
        count_feasible=feasible,
        status="ok" if ok else "too_few",
        rate=feasible / paired if ok else None,
    )


PoolLookup = Callable[[str, LayoverBand, TimeOfDay], HubPool]


def minimum_connection(hub: str, partner: bool, params: SearchParameters) -> int:
    """The builder's minimum connection time (``ItineraryRules.min_connection_for``): the
    hub's own minimum or the default, and at least the partner minimum for partner pairs."""
    base = params.min_connection_by_hub.get(hub, params.min_connection_min)
    return max(base, params.min_connection_partner_min) if partner else base


HALF_DAY = 720


def reason_of(
    first: FlightRecord,
    second: FlightRecord,
    hubs: Sequence[str],
    params: SearchParameters = PARAMETERS,
) -> tuple[NotCoveredReason, int | None, int]:
    """The first reason that applies to two legs (decisions D22, D25), with the layover and
    the minimum connection time that applies: no meeting airport; back to the origin (a
    round trip); an airport where no connection is covered; airlines the builder never
    pairs; a second flight that leaves before the first arrives; a layover outside the
    limits; otherwise not sold or too rare. Clock times wrap at midnight, so a gap of more
    than 12 hours forwards is read as the shorter gap backwards when the second flight
    leaves earlier by the clock, or the first lands after midnight (review rounds 3 and 5)."""
    if first.dest != second.origin:
        return "no_meeting_airport", None, params.min_connection_min
    hub = first.dest
    layover = (second.dep_local_min - first.arr_local_min) % 1440
    if second.dest == first.origin:
        return "returns_to_origin", layover, params.min_connection_min
    if hub not in hubs:
        return "no_covered_connections_there", layover, params.min_connection_min
    may, partner = paired(first.flight_number[:2], second.flight_number[:2], params)
    if not may:
        return "airlines_not_paired", layover, params.min_connection_min
    minimum = minimum_connection(hub, partner, params)
    # Later by the clock on the day the first flight lands is a long wait, not an early
    # departure, unless the first flight lands after midnight (review round 5). Local times
    # can also step back a little on a short flight into an earlier time zone, so only a
    # large step back is midnight (review round 6).
    crossed_midnight = first.dep_local_min - first.arr_local_min > HALF_DAY
    earlier = second.dep_local_min < first.arr_local_min or crossed_midnight
    if layover > max(HALF_DAY, params.max_layover_min) and earlier:
        return "leaves_before_arrival", layover, minimum
    if not minimum <= layover <= params.max_layover_min:
        return "layover_outside_limits", layover, minimum
    return "not_sold_or_rare", layover, minimum


def not_covered(
    first: FlightRecord,
    second: FlightRecord,
    connecting: Sequence[str],
    pool: PoolLookup,
    params: SearchParameters = PARAMETERS,
) -> UncoveredPair:
    """The reason for two given legs, with its facts and, for ``not_sold_or_rare``, the
    hub pool."""
    hubs = sorted(set(connecting))
    reason, layover, minimum = reason_of(first, second, hubs, params)
    meets = reason != "no_meeting_airport"
    early = reason == "leaves_before_arrival"
    pooled = (
        pool(first.dest, band(layover or 0), time_of_day(first.arr_local_min))
        if reason == "not_sold_or_rare"
        else None
    )
    return UncoveredPair(
        reason=reason,
        first=first,
        second=second,
        hub=first.dest if meets else None,
        layover_min=None if early else layover,
        leaves_early_min=1440 - layover if early and layover is not None else None,
        min_connection_min=minimum,
        max_layover_min=params.max_layover_min,
        hub_pool=pooled,
    )


# Reasons from the most informative (the flights could connect) to the least.
_REASON_RANK: dict[str, int] = {
    "not_sold_or_rare": 0,
    "layover_outside_limits": 1,
    "leaves_before_arrival": 2,
    "airlines_not_paired": 3,
    "no_covered_connections_there": 4,
    "returns_to_origin": 5,
    "no_meeting_airport": 6,
}


def not_covered_from_legs(
    first: Sequence[FlightRecord],
    second: Sequence[FlightRecord],
    connecting: Sequence[str],
    pool: PoolLookup,
    params: SearchParameters = PARAMETERS,
) -> tuple[UncoveredPair, bool]:
    """The reason for two flight numbers, from every leg each flew (review round 2: most
    numbers fly several legs, and the meeting one is often not the most flown). A pair of
    legs that meet is preferred, in the asked order first, then reversed; among them the
    most informative reason, then the most combined days, then the earliest departures.
    When no legs meet in either order, the usual legs are compared. Returns the reason and
    whether the legs are in reverse of the asked order."""
    hubs = sorted(set(connecting))
    for swapped, (xs, ys) in ((False, (first, second)), (True, (second, first))):
        meeting = [(a, b) for a in xs for b in ys if a.dest == b.origin]
        if meeting:
            a, b = min(
                meeting,
                key=lambda ab: (
                    _REASON_RANK[reason_of(ab[0], ab[1], hubs, params)[0]],
                    -(ab[0].scheduled_days + ab[1].scheduled_days),
                    ab[0].dep_local_min,
                    ab[1].dep_local_min,
                    ab[0].origin,
                    ab[1].dest,
                ),
            )
            return not_covered(a, b, hubs, pool, params), swapped
    return not_covered(usual_leg(first), usual_leg(second), hubs, pool, params), False

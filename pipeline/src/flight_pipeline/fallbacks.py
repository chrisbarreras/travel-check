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
    UncoveredPair,
    NotCoveredReason,
    SearchParameters,
    SmallSample,
    TimeOfDay,
)

PARAMETERS = SearchParameters(
    small_sample_floor=5,
    min_sample_days=30,
    on_time_minutes=15,
    pool_min_itineraries=3,
    pool_min_days=30,
    layover_bands=["lt45", "45_59", "60_89", "90_119", "ge120"],
    min_connection_min=30,
    max_layover_min=240,
)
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


def not_covered(
    first: FlightRecord,
    second: FlightRecord,
    analyzed_hubs: Sequence[str],
    pool: PoolLookup,
    params: SearchParameters = PARAMETERS,
) -> UncoveredPair:
    """The first reason that applies (decision D22), judged from the usual legs."""
    hubs = sorted(set(analyzed_hubs))

    def make(
        reason: NotCoveredReason, hub: str | None, layover: int | None, pooled: HubPool | None
    ) -> UncoveredPair:
        return UncoveredPair(
            reason=reason,
            first=first,
            second=second,
            hub=hub,
            analyzed_hubs=hubs,
            layover_min=layover,
            min_connection_min=params.min_connection_min,
            max_layover_min=params.max_layover_min,
            hub_pool=pooled,
        )

    if first.dest != second.origin:
        return make("no_meeting_airport", None, None, None)
    hub = first.dest
    layover = (second.dep_local_min - first.arr_local_min) % 1440
    if hub not in hubs:
        return make("hub_not_analyzed", hub, layover, None)
    if not params.min_connection_min <= layover <= params.max_layover_min:
        return make("layover_outside_limits", hub, layover, None)
    pooled = pool(hub, band(layover), time_of_day(first.arr_local_min))
    return make("not_sold_or_rare", hub, layover, pooled)

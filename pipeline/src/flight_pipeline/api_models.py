"""Shapes of the Travel Check API's responses (specs/006-risk-api data-model.md).

Like the showcase models, these are the single definition: the JSON Schema and TypeScript
types in ``shared/`` are generated from them (``flight-pipeline schemas``), and the API's
OpenAPI document is built from them. The route and itinerary payloads are the Phase 1
models, unchanged.
"""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from flight_pipeline.showcase.models import (
    Airline,
    AirportInfo,
    DataPeriod,
    Iata,
    LocalMinute,
    MonthRate,
    NonNegInt,
    Rate,
    RouteFile,
    Share,
    ShowcaseItinerary,
    _Model,  # pyright: ignore[reportPrivateUsage]
)

Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
RouteId = Annotated[str, Field(pattern=r"^[A-Z0-9]{3}-[A-Z0-9]{3}$")]
# Transfer times the rate endpoint accepts: whole minutes up to the maximum layover.
TRANSFER_MIN_MIN = 0
TRANSFER_MAX_MIN = 240


class DataVersion(_Model):
    """The identities that change the data, as in the Phase 1 manifest (research R4): the
    package version, the commit the data was built from (so a fix without a version bump
    still gives a new version; review round 1), and the configuration and notes checksums."""

    code_version: Annotated[str, Field(min_length=1)]
    git_commit: Annotated[str, Field(min_length=1)]
    config_sha256: Sha256
    notes_sha256: Sha256

    def header(self) -> str:
        return (
            f"{self.code_version}+{self.git_commit[:12]}+"
            f"{self.config_sha256[:12]}+{self.notes_sha256[:12]}"
        )


class Health(_Model):
    status: Literal["ok"]
    data_version: DataVersion
    built_at: str
    # The commit the running image was built from, so a post-deploy check can tell a new
    # deploy from the previous one ("unknown" outside a built image).
    image_commit: Annotated[str, Field(min_length=1)]


class CoveredRoute(_Model):
    route_id: RouteId
    origin: Iata
    dest: Iata
    itinerary_count: Annotated[int, Field(ge=1)]
    showcase: bool

    @model_validator(mode="after")
    def _ends(self) -> CoveredRoute:
        if self.origin == self.dest:
            raise ValueError("origin and dest must differ")
        if self.route_id != f"{self.origin}-{self.dest}":
            raise ValueError("route_id must be origin-dest")
        return self


class RouteList(_Model):
    data_version: DataVersion
    period: DataPeriod
    routes: list[CoveredRoute]

    @model_validator(mode="after")
    def _ordered(self) -> RouteList:
        ids = [r.route_id for r in self.routes]
        if len(set(ids)) != len(ids):
            raise ValueError("each route must be listed once")
        if ids != sorted(ids):
            raise ValueError("routes must be sorted by route_id")
        return self


def route_airport_codes(route: RouteFile) -> list[str]:
    """The airports a route document names: its two ends and every hub, sorted."""
    origin, dest = route.route_id.split("-")
    return sorted({origin, dest} | {i.hub for i in route.itineraries})


class ApiRoute(_Model):
    data_version: DataVersion
    route: RouteFile
    airports: list[AirportInfo]

    @model_validator(mode="after")
    def _airports(self) -> ApiRoute:
        codes = [a.code for a in self.airports]
        if codes != sorted(codes):
            raise ValueError("airports must be sorted by code")
        if codes != route_airport_codes(self.route):
            raise ValueError("airports must be exactly the route's ends and hubs")
        return self


class ApiItinerary(_Model):
    data_version: DataVersion
    route_id: RouteId
    period: DataPeriod
    itinerary: ShowcaseItinerary


class TransferRate(_Model):
    """An itinerary's connection feasibility at one transfer time (the shared rule of
    ``shared/test-cases/slack-feasibility.json``)."""

    data_version: DataVersion
    route_id: RouteId
    itinerary_id: Annotated[str, Field(min_length=1)]
    transfer_min: Annotated[int, Field(ge=TRANSFER_MIN_MIN, le=TRANSFER_MAX_MIN)]
    boarding_cutoff_min: NonNegInt
    paired_days: NonNegInt
    count_feasible: NonNegInt
    status: Literal["ok", "insufficient_data"]
    rate: Share | None
    period: DataPeriod
    definition_key: Literal["connection_feasibility"]

    @model_validator(mode="after")
    def _consistent(self) -> TransferRate:
        if self.count_feasible > self.paired_days:
            raise ValueError("count_feasible exceeds paired_days")
        if (self.status == "insufficient_data") != (self.rate is None):
            raise ValueError("rate must be null exactly when the status is insufficient_data")
        if self.rate is not None and abs(self.rate - self.count_feasible / self.paired_days) > 1e-6:
            raise ValueError("rate does not match count_feasible / paired_days")
        return self


ErrorKind = Literal[
    "not_covered", "reverse_covered", "bad_request", "not_found", "too_many_requests", "starting"
]


class ApiError(_Model):
    error: ErrorKind
    message: Annotated[str, Field(min_length=1)]
    reverse_route_id: RouteId | None = None
    retry_after_s: Annotated[int, Field(ge=1)] | None = None

    @model_validator(mode="after")
    def _fields_for_kind(self) -> ApiError:
        if (self.error == "reverse_covered") != (self.reverse_route_id is not None):
            raise ValueError("reverse_route_id is set exactly for reverse_covered")
        if (self.error == "too_many_requests") != (self.retry_after_s is not None):
            raise ValueError("retry_after_s is set exactly for too_many_requests")
        return self


# --- Search (specs/007-route-search data-model.md) -------------------------------------

MAX_LOOKUP_MATCHES = 50


class CoveredAirport(_Model):
    """An airport that starts or ends a covered route, with its covered arrivals."""

    code: Iata
    name: Annotated[str, Field(min_length=1)]
    city: Annotated[str, Field(min_length=1)]
    destinations: list[Iata]

    @model_validator(mode="after")
    def _destinations(self) -> CoveredAirport:
        d = self.destinations
        if d != sorted(set(d)):
            raise ValueError("destinations must be sorted and unique")
        if self.code in d:
            raise ValueError("destinations must not contain the airport itself")
        return self


class AirportList(_Model):
    data_version: DataVersion
    period: DataPeriod
    airports: list[CoveredAirport]

    @model_validator(mode="after")
    def _airports(self) -> AirportList:
        codes = [a.code for a in self.airports]
        if codes != sorted(set(codes)):
            raise ValueError("airports must be sorted by code and unique")
        listed = set(codes)
        missing = sorted({d for a in self.airports for d in a.destinations} - listed)
        if missing:
            raise ValueError(f"airports must list every destination; missing {missing}")
        return self


class FlightRef(_Model):
    """One flight number as asked, normalized, and whether the on-time data has it."""

    airline: Annotated[str, Field(pattern=r"^[A-Z0-9]{2}$")]
    number: Annotated[int, Field(ge=1, le=9999)]
    in_data: bool

    def code(self) -> str:
        return f"{self.airline}{self.number}"


class MatchedLeg(_Model):
    role: Literal["inbound", "outbound"]
    flight_number: Annotated[str, Field(pattern=r"^[A-Z0-9]{2}[1-9][0-9]{0,3}$")]
    share_of_days: Annotated[float, Field(gt=0.0, le=1.0)]


# --- Coverage fallbacks (specs/008-coverage-fallbacks data-model.md) --------------------


class SmallSample(_Model):
    """Counts below the minimum sample, with the 95% Wilson interval in whole tenths
    (constitution I: never a percentage, rank or comparison)."""

    observed_days: Annotated[int, Field(ge=1)]
    count: NonNegInt
    low_tenths: Annotated[int, Field(ge=0, le=10)]
    high_tenths: Annotated[int, Field(ge=0, le=10)]

    @model_validator(mode="after")
    def _consistent(self) -> SmallSample:
        if self.count > self.observed_days:
            raise ValueError("count exceeds observed_days")
        if self.low_tenths > self.high_tenths:
            raise ValueError("low_tenths exceeds high_tenths")
        return self


class SearchParameters(_Model):
    """The fallback parameters, published with the data (decision D24)."""

    small_sample_floor: Annotated[int, Field(ge=1)]
    min_sample_days: Annotated[int, Field(ge=1)]
    on_time_minutes: NonNegInt
    pool_min_itineraries: Annotated[int, Field(ge=1)]
    pool_min_days: Annotated[int, Field(ge=1)]
    layover_bands: list[str]
    min_connection_min: NonNegInt
    max_layover_min: Annotated[int, Field(ge=1)]
    # The itinerary builder's own rules (config [itineraries]; review round 1): flights
    # connect within one marketing airline or a listed partner pair, which needs the
    # partner minimum connection time.
    min_connection_partner_min: NonNegInt
    partners: list[list[str]]
    min_connection_by_hub: dict[str, NonNegInt] = Field(default_factory=dict)


class FlightRecord(_Model):
    """One flight number on one leg over the period: its own record, not a connection's."""

    flight_number: Annotated[str, Field(pattern=r"^[A-Z0-9]{2}[1-9][0-9]{0,3}$")]
    origin: Iata
    dest: Iata
    dep_local_min: LocalMinute
    arr_local_min: LocalMinute
    scheduled_days: Annotated[int, Field(ge=1)]
    on_time: NonNegInt
    cancelled: NonNegInt
    diverted: NonNegInt
    excluded: NonNegInt
    status: Literal["ok", "insufficient_data"]
    on_time_rate: Share | None
    small_sample: SmallSample | None

    @model_validator(mode="after")
    def _consistent(self) -> FlightRecord:
        if self.origin == self.dest:
            raise ValueError("origin and dest must differ")
        if self.on_time + self.cancelled + self.diverted + self.excluded > self.scheduled_days:
            raise ValueError("on_time, cancelled, diverted and excluded exceed scheduled_days")
        if (self.status == "ok") != (self.on_time_rate is not None):
            raise ValueError("on_time_rate is set exactly when status is ok")
        counted = self.scheduled_days - self.excluded
        if self.on_time_rate is not None and abs(self.on_time_rate - self.on_time / counted) > 1e-6:
            raise ValueError("on_time_rate does not match on_time / (scheduled_days - excluded)")
        if self.status == "ok" and self.small_sample is not None:
            raise ValueError("small_sample is only for insufficient data")
        if self.small_sample is not None and (
            self.small_sample.observed_days != counted or self.small_sample.count != self.on_time
        ):
            raise ValueError("small_sample must count this record's days")
        return self


class FlightRecords(_Model):
    flight: FlightRef
    legs: Annotated[list[FlightRecord], Field(max_length=10)]
    total_legs: NonNegInt

    @model_validator(mode="after")
    def _consistent(self) -> FlightRecords:
        if self.total_legs < len(self.legs):
            raise ValueError("total_legs must count every leg")
        if bool(self.legs) != self.flight.in_data:
            raise ValueError("legs are empty exactly when the number is not in the data")
        code = self.flight.code()
        if any(leg.flight_number != code for leg in self.legs):
            raise ValueError("legs must be this flight's")
        deps = [leg.dep_local_min for leg in self.legs]
        if deps != sorted(deps):
            raise ValueError("legs must be ordered by usual departure")
        return self


LayoverBand = Literal["lt45", "45_59", "60_89", "90_119", "ge120"]
TimeOfDay = Literal["morning", "afternoon", "evening"]


class HubPool(_Model):
    """Similar covered connections at a hub, pooled: not specific to any flights (D20)."""

    hub: Iata
    band: LayoverBand
    time_of_day: TimeOfDay
    itineraries: NonNegInt
    paired_days: NonNegInt
    count_feasible: NonNegInt
    status: Literal["ok", "too_few"]
    rate: Share | None

    @model_validator(mode="after")
    def _consistent(self) -> HubPool:
        if self.count_feasible > self.paired_days:
            raise ValueError("count_feasible exceeds paired_days")
        if (self.status == "ok") != (self.rate is not None):
            raise ValueError("rate is set exactly when status is ok")
        if self.rate is not None and abs(self.rate - self.count_feasible / self.paired_days) > 1e-6:
            raise ValueError("rate does not match count_feasible / paired_days")
        return self


NotCoveredReason = Literal[
    "no_meeting_airport",
    "returns_to_origin",
    "hub_not_analyzed",
    "airlines_not_paired",
    "leaves_before_arrival",
    "layover_outside_limits",
    "not_sold_or_rare",
]


class UncoveredPair(_Model):
    """Why two flights in the data form no covered itinerary, with the facts (D22)."""

    reason: NotCoveredReason
    first: FlightRecord
    second: FlightRecord
    hub: Iata | None
    analyzed_hubs: list[Iata]
    layover_min: NonNegInt | None
    # How long before the first flight's arrival the second usually leaves (review round 3).
    leaves_early_min: Annotated[int, Field(ge=1, lt=720)] | None
    min_connection_min: NonNegInt
    max_layover_min: Annotated[int, Field(ge=1)]
    hub_pool: HubPool | None

    @model_validator(mode="after")
    def _consistent(self) -> UncoveredPair:
        meets = self.first.dest == self.second.origin
        if (self.reason == "no_meeting_airport") == meets:
            raise ValueError("no_meeting_airport exactly when the flights do not meet")
        if (self.hub is None) != (self.reason == "no_meeting_airport"):
            raise ValueError("hub is set exactly when the flights meet")
        if self.hub is not None and self.hub != self.first.dest:
            raise ValueError("hub must be where the flights meet")
        early = self.reason == "leaves_before_arrival"
        if (self.leaves_early_min is not None) != early:
            raise ValueError("leaves_early_min is set exactly for leaves_before_arrival")
        if (self.layover_min is None) != (self.reason == "no_meeting_airport" or early):
            raise ValueError("layover_min is set exactly when there is a layover at the hub")
        if self.analyzed_hubs != sorted(set(self.analyzed_hubs)):
            raise ValueError("analyzed_hubs must be sorted and unique")
        if self.reason == "hub_not_analyzed" and self.hub in self.analyzed_hubs:
            raise ValueError("hub_not_analyzed needs a hub outside analyzed_hubs")
        if (self.hub_pool is not None) != (self.reason == "not_sold_or_rare"):
            raise ValueError("hub_pool is set exactly for not_sold_or_rare")
        return self


class LookupMatch(_Model):
    """One covered itinerary a lookup found; every value is its route document's."""

    route_id: RouteId
    itinerary_id: Annotated[str, Field(min_length=1)]
    origin: Iata
    hub: Iata
    dest: Iata
    airline: Airline
    airline_out: Airline
    dep_local_min: LocalMinute
    arr_local_min: LocalMinute
    layover_min: NonNegInt
    result: Rate
    legs: list[MatchedLeg]
    # With a date in the period: whether the itinerary connected that day (its paired days),
    # and whether its flights carried the asked numbers that day (review round 1).
    connected_on_date: bool | None
    numbers_on_date: bool | None
    month: MonthRate | None
    # From the small-sample floor up to the minimum sample (specs/008).
    small_sample: SmallSample | None

    @model_validator(mode="after")
    def _consistent(self) -> LookupMatch:
        if self.route_id != f"{self.origin}-{self.dest}":
            raise ValueError("route_id must be origin-dest")
        if self.hub in (self.origin, self.dest):
            raise ValueError("hub must differ from origin and dest")
        if self.small_sample is not None and (
            self.result.status != "insufficient_data"
            or self.small_sample.observed_days != self.result.paired_days
            or self.small_sample.count != self.result.count_feasible
        ):
            raise ValueError("small_sample must count this itinerary's insufficient result")
        roles = [leg.role for leg in self.legs]
        if roles not in (["inbound"], ["outbound"], ["inbound", "outbound"]):
            raise ValueError("legs must be the inbound leg, the outbound leg, or both in order")
        return self


LookupOutcome = Literal["found", "number_not_in_data", "no_covered_connection", "not_on_date"]


def match_order_key(m: LookupMatch) -> tuple[int, float, int, str]:
    """Rate descending, then paired days descending, insufficient data last, then id."""
    rate = m.result.rate
    return (
        1 if rate is None else 0,
        -(rate if rate is not None else 0.0),
        -m.result.paired_days,
        m.itinerary_id,
    )


class Lookup(_Model):
    data_version: DataVersion
    period: DataPeriod
    flights: Annotated[list[FlightRef], Field(min_length=1, max_length=2)]
    date: dt.date | None
    date_in_period: bool | None
    history_month: str | None
    outcome: LookupOutcome
    swapped: bool
    matches: Annotated[list[LookupMatch], Field(max_length=MAX_LOOKUP_MATCHES)]
    total_matches: NonNegInt
    using_either: Annotated[list[LookupMatch], Field(max_length=MAX_LOOKUP_MATCHES)]
    # specs/008: each asked flight's own record, and for two flights that form no covered
    # itinerary, why, with covered alternatives between the same two airports.
    records: list[FlightRecords]
    not_covered: UncoveredPair | None
    alternatives: Annotated[list[LookupMatch], Field(max_length=5)]
    alternatives_total: NonNegInt

    @model_validator(mode="after")
    def _consistent(self) -> Lookup:
        if (self.date is None) != (self.date_in_period is None):
            raise ValueError("date_in_period is null exactly when date is null")
        if (self.date_in_period is False) != (self.history_month is not None):
            raise ValueError("history_month is set exactly when the date is outside the period")
        if self.history_month is not None:
            first = dt.date.fromisoformat(self.history_month + "-01")
            start = self.period.start.replace(day=1)
            if not start <= first <= self.period.end:
                raise ValueError("history_month must be a month of the period")
        empty = self.outcome in ("number_not_in_data", "no_covered_connection")
        if empty == bool(self.matches):
            raise ValueError("matches must be empty exactly for not-found outcomes")
        if self.using_either and self.outcome != "no_covered_connection":
            raise ValueError("using_either is only for no_covered_connection")
        if self.outcome == "not_on_date" and self.date_in_period is not True:
            raise ValueError("not_on_date needs a date in the period")
        if self.total_matches < len(self.matches):
            raise ValueError("total_matches must count every match")
        for m in self.matches + self.using_either:
            if (m.connected_on_date is not None) != (self.date_in_period is True):
                raise ValueError("connected_on_date is set exactly for a date in the period")
            if (m.numbers_on_date is not None) != (self.date_in_period is True):
                raise ValueError("numbers_on_date is set exactly for a date in the period")
            if (m.month is not None) != (self.date_in_period is False):
                raise ValueError("month is set exactly for a date outside the period")
        if self.outcome == "not_on_date" and any(m.connected_on_date for m in self.matches):
            raise ValueError("not_on_date matches did not connect that day")
        if [r.flight for r in self.records] != self.flights:
            raise ValueError("records must follow flights")
        if self.not_covered is not None and (
            self.outcome != "no_covered_connection" or len(self.flights) != 2
        ):
            raise ValueError("not_covered is only for two flights with no covered connection")
        if self.alternatives and self.not_covered is None:
            raise ValueError("alternatives come with not_covered")
        if self.alternatives_total < len(self.alternatives):
            raise ValueError("alternatives_total must count every alternative")
        for name, ms in (
            ("matches", self.matches),
            ("using_either", self.using_either),
            ("alternatives", self.alternatives),
        ):
            keys = [match_order_key(m) for m in ms]
            if keys != sorted(keys):
                raise ValueError(f"{name} must be in feasibility order")
        return self


class SmallSamples(_Model):
    """A route's itineraries with small-sample feedback (browse rows, specs/008)."""

    data_version: DataVersion
    route_id: RouteId
    parameters: SearchParameters
    items: dict[str, SmallSample]


class PairCoverage(_Model):
    """What is covered for two airports in each direction, and which hubs serve them."""

    data_version: DataVersion
    origin: Iata
    dest: Iata
    covered: bool
    reverse_covered: bool
    hubs_from_origin: list[Iata]
    hubs_to_dest: list[Iata]

    @model_validator(mode="after")
    def _consistent(self) -> PairCoverage:
        if self.origin == self.dest:
            raise ValueError("origin and dest must differ")
        for hubs in (self.hubs_from_origin, self.hubs_to_dest):
            if hubs != sorted(set(hubs)):
                raise ValueError("hubs must be sorted and unique")
        return self


# --- Trips with two stops (specs/010-multi-stop data-model.md) --------------------------

TWO_STOP_DEFINITION = (
    "The share of days on which the whole trip worked: no flight was cancelled or diverted, and "
    "at both stops the actual time between the flights was enough to change planes and reach the "
    "gate before boarding closed. The days counted are those on which all three flights were "
    "scheduled to connect."
)
MAX_TWO_STOP_TRIPS = 50
FlightNumber = Annotated[str, Field(pattern=r"^[A-Z0-9]{2}[1-9][0-9]{0,3}$")]


class TwoStopParameters(_Model):
    """The rules of two-stop trips, published with the data (FR-014). The connection rules are
    the one-stop ones."""

    min_sold_passengers: Annotated[int, Field(ge=1)]
    recurrence_threshold: Share
    min_sample_days: Annotated[int, Field(ge=1)]
    month_min_days: Annotated[int, Field(ge=1)]
    boarding_cutoff_min: NonNegInt


class TwoStopLeg(_Model):
    """One flight of a trip: its usual number and the usual schedule's local times."""

    origin: Iata
    dest: Iata
    airline: Airline
    flight_number: FlightNumber
    share_of_days: Annotated[float, Field(gt=0.0, le=1.0)]
    dep_local_min: LocalMinute
    arr_local_min: LocalMinute


class TwoStopConnection(_Model):
    """One of a trip's two connections, on the trip's own paired days. ``count_feasible`` and
    ``rate``: this connection alone. ``failed_here``: days that failed at it first."""

    airport: Iata
    layover_min: NonNegInt
    min_connection_min: NonNegInt
    count_feasible: NonNegInt
    rate: Share | None
    failed_here: NonNegInt


class TwoStopMonth(_Model):
    month: Annotated[str, Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]
    paired_days: NonNegInt
    count_worked: NonNegInt
    rate: Share | None


class TwoStopTrip(_Model):
    itinerary_id: Annotated[str, Field(min_length=1)]
    route_id: RouteId
    legs: Annotated[list[TwoStopLeg], Field(min_length=3, max_length=3)]
    connections: Annotated[list[TwoStopConnection], Field(min_length=2, max_length=2)]
    travel_min: Annotated[int, Field(ge=1)]
    # Days from the local date of departure to that of arrival; from Guam it can be 0 or less.
    arr_day_offset: Annotated[int, Field(ge=-1, le=3)]
    sold_passengers: Annotated[int, Field(ge=1)]
    status: Literal["ok", "insufficient_data"]
    rate: Share | None
    paired_days: NonNegInt
    count_worked: NonNegInt
    # Paired days with a cancelled, or else a diverted, flight: they overlap ``failed_here``.
    cancelled_days: NonNegInt
    diverted_days: NonNegInt
    excluded_quality: NonNegInt
    months: list[TwoStopMonth]

    @model_validator(mode="after")
    def _consistent(self) -> TwoStopTrip:
        a, b, c = self.legs
        first, second = self.connections
        if a.dest != b.origin or b.dest != c.origin:
            raise ValueError("each flight must leave from where the one before arrives")
        if len({a.origin, a.dest, b.dest, c.dest}) != 4:
            raise ValueError("a trip visits four different airports")
        if self.route_id != f"{a.origin}-{c.dest}":
            raise ValueError("route_id must be origin-dest")
        if [first.airport, second.airport] != [a.dest, b.dest]:
            raise ValueError("connections must be at the trip's stops")
        n, worked = self.paired_days, self.count_worked
        if worked + first.failed_here + second.failed_here != n:
            raise ValueError("worked and failed days must add up to paired_days")
        if first.failed_here != n - first.count_feasible:
            raise ValueError("the first connection's failures are the days it did not work")
        if not worked <= second.count_feasible <= n:
            raise ValueError("the second connection worked on every day the trip did")
        if self.cancelled_days + self.diverted_days > n - worked:
            raise ValueError("a day with a cancelled or diverted flight cannot have worked")
        ok = self.status == "ok"
        for rate, count in (
            (self.rate, worked),
            (first.rate, first.count_feasible),
            (second.rate, second.count_feasible),
        ):
            if (rate is not None) != ok:
                raise ValueError("rates are given exactly when the status is ok")
            if rate is not None and abs(rate - count / n) > 1e-6:
                raise ValueError("a rate does not match its counts")
        if (
            sum(m.paired_days for m in self.months) != n
            or sum(m.count_worked for m in self.months) != worked
        ):
            raise ValueError("the months must add up to the trip")
        return self


def two_stop_order_key(t: TwoStopTrip) -> tuple[int, float, int, str]:
    """Rate descending, then paired days descending, insufficient data last, then id."""
    return (
        1 if t.rate is None else 0,
        -(t.rate if t.rate is not None else 0.0),
        -t.paired_days,
        t.itinerary_id,
    )


class TwoStopRoute(_Model):
    """The covered two-stop trips between two airports, the most reliable first."""

    data_version: DataVersion
    period: DataPeriod
    route_id: RouteId
    definition: Annotated[str, Field(min_length=1)]
    parameters: TwoStopParameters
    trips: Annotated[list[TwoStopTrip], Field(max_length=MAX_TWO_STOP_TRIPS)]
    total: NonNegInt

    @model_validator(mode="after")
    def _consistent(self) -> TwoStopRoute:
        if any(t.route_id != self.route_id for t in self.trips):
            raise ValueError("trips must be this route's")
        keys = [two_stop_order_key(t) for t in self.trips]
        if keys != sorted(keys):
            raise ValueError("trips must be in feasibility order")
        if self.total < len(self.trips):
            raise ValueError("total must count every trip")
        return self


# What the data says about a trip on one day of the period: it was scheduled to connect and is
# counted; it was, but a flight's actual times are missing; a later flight is dated outside the
# period, so nothing is known; or the flights were not scheduled to connect.
TwoStopDay = Literal["connected", "not_counted", "outside_data", "not_connected"]


class TwoStopMatch(_Model):
    trip: TwoStopTrip
    # The share of each flight's days that carried the asked number, in travel order.
    number_shares: Annotated[
        list[Annotated[float, Field(gt=0.0, le=1.0)]], Field(min_length=3, max_length=3)
    ]
    on_date: TwoStopDay | None
    numbers_on_date: bool | None


class TwoStopLookup(_Model):
    """A lookup of three flight numbers."""

    data_version: DataVersion
    period: DataPeriod
    definition: Annotated[str, Field(min_length=1)]
    parameters: TwoStopParameters
    flights: Annotated[list[FlightRef], Field(min_length=3, max_length=3)]
    date: dt.date | None
    date_in_period: bool | None
    history_month: str | None
    outcome: Literal["found", "number_not_in_data", "no_covered_trip", "not_on_date"]
    # The flights in the order they are flown, when it is not the asked order.
    travel_order: list[FlightNumber] | None
    matches: Annotated[list[TwoStopMatch], Field(max_length=MAX_LOOKUP_MATCHES)]
    total_matches: NonNegInt
    records: list[FlightRecords]

    @model_validator(mode="after")
    def _consistent(self) -> TwoStopLookup:
        if (self.date is None) != (self.date_in_period is None):
            raise ValueError("date_in_period is null exactly when date is null")
        if (self.date_in_period is False) != (self.history_month is not None):
            raise ValueError("history_month is set exactly when the date is outside the period")
        if bool(self.matches) != (self.outcome in ("found", "not_on_date")):
            raise ValueError("matches must be empty exactly for not-found outcomes")
        if self.outcome == "not_on_date" and self.date_in_period is not True:
            raise ValueError("not_on_date needs a date in the period")
        if self.total_matches < len(self.matches):
            raise ValueError("total_matches must count every match")
        for m in self.matches:
            dated = self.date_in_period is True
            if (m.on_date is not None, m.numbers_on_date is not None) != (dated, dated):
                raise ValueError("the day's facts are set exactly for a date in the period")
        if self.date_in_period is True and self.matches:
            none = all(m.on_date == "not_connected" for m in self.matches)
            shown_all = self.total_matches == len(self.matches)
            if none != (self.outcome == "not_on_date") and (shown_all or not none):
                raise ValueError("not_on_date means that no match was scheduled to connect")
        if [r.flight for r in self.records] != self.flights:
            raise ValueError("records must follow flights")
        codes = [f.code() for f in self.flights]
        if self.travel_order is not None and (
            sorted(self.travel_order) != sorted(codes) or self.travel_order == codes
        ):
            raise ValueError("travel_order must be the flights in another order")
        keys = [two_stop_order_key(m.trip) for m in self.matches]
        if keys != sorted(keys):
            raise ValueError("matches must be in feasibility order")
        return self


PUBLISHED_API_MODELS: tuple[type[BaseModel], ...] = (
    Health,
    RouteList,
    ApiRoute,
    ApiItinerary,
    TransferRate,
    ApiError,
    AirportList,
    Lookup,
    SmallSamples,
    PairCoverage,
    TwoStopRoute,
    TwoStopLookup,
)

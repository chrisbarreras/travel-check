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

    @model_validator(mode="after")
    def _consistent(self) -> LookupMatch:
        if self.route_id != f"{self.origin}-{self.dest}":
            raise ValueError("route_id must be origin-dest")
        if self.hub in (self.origin, self.dest):
            raise ValueError("hub must differ from origin and dest")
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
        for name, ms in (("matches", self.matches), ("using_either", self.using_either)):
            keys = [match_order_key(m) for m in ms]
            if keys != sorted(keys):
                raise ValueError(f"{name} must be in feasibility order")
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
)

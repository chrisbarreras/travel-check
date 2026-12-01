"""Shapes of the Travel Check API's responses (specs/006-risk-api data-model.md).

Like the showcase models, these are the single definition: the JSON Schema and TypeScript
types in ``shared/`` are generated from them (``flight-pipeline schemas``), and the API's
OpenAPI document is built from them. The route and itinerary payloads are the Phase 1
models, unchanged.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from flight_pipeline.showcase.models import (
    AirportInfo,
    DataPeriod,
    Iata,
    NonNegInt,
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


PUBLISHED_API_MODELS: tuple[type[BaseModel], ...] = (
    Health,
    RouteList,
    ApiRoute,
    ApiItinerary,
    TransferRate,
    ApiError,
)

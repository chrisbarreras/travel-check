"""Run-time settings, from the environment (specs/006 contracts/api.md, research R7)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_ORIGINS = (
    "https://chrisbarreras.github.io",
    # The owner's domain, ready before the site moves there (docs/app-release.md).
    "https://travelcheck.barreras.codes",
    "http://localhost:5173",
    "http://localhost:4173",
)


@dataclass(frozen=True)
class Limits:
    """Requests per client (research R7): route documents per minute and per hour, and
    every other endpoint per minute."""

    route_per_minute: int = 30
    route_per_hour: int = 600
    other_per_minute: int = 120
    # Itinerary and rate requests also return data (one itinerary's daily series each), so
    # they get an hourly cap too: 146,444 itineraries take one client over 48 hours
    # (SC-007; review round 2).
    other_per_hour: int = 3000


@dataclass(frozen=True)
class Settings:
    database: Path
    allowed_origins: tuple[str, ...] = DEFAULT_ORIGINS
    limits: Limits = field(default_factory=Limits)
    # The commit the image was built from (build argument GIT_COMMIT), shown by /v1/health.
    image_commit: str = "unknown"
    # Where the request limits read the client's address (limits.client_id): a header the
    # host's edge sets (TRAVELCHECK_CLIENT_HEADER), else the X-Forwarded-For entry this many
    # places from the right (TRAVELCHECK_FORWARDED_HOPS).
    client_header: str | None = None
    trusted_hops: int = 0

    @classmethod
    def from_env(cls) -> Settings:
        """``TRAVELCHECK_DB`` (required), ``TRAVELCHECK_ORIGINS`` (comma-separated),
        ``TRAVELCHECK_CLIENT_HEADER`` and ``TRAVELCHECK_FORWARDED_HOPS``."""
        db = os.environ.get("TRAVELCHECK_DB")
        if not db:
            raise RuntimeError("TRAVELCHECK_DB must name the API database file")
        origins = os.environ.get("TRAVELCHECK_ORIGINS")
        allowed = (
            tuple(o.strip() for o in origins.split(",") if o.strip())
            if origins
            else DEFAULT_ORIGINS
        )
        return cls(
            database=Path(db),
            allowed_origins=allowed,
            image_commit=os.environ.get("GIT_COMMIT") or "unknown",
            client_header=(os.environ.get("TRAVELCHECK_CLIENT_HEADER") or "").strip().lower()
            or None,
            trusted_hops=int(os.environ.get("TRAVELCHECK_FORWARDED_HOPS") or "0"),
        )

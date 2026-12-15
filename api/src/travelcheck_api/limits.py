"""Per-client request limits (specs/006 FR-011, research R7): token buckets held in memory.

They make reading the whole dataset slow (SC-007) without getting in the way of a visitor.
A restart resets them, which is acceptable for a deterrent.
"""

from __future__ import annotations

import math
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from travelcheck_api.settings import Limits

Kind = Literal["route", "other"]


@dataclass
class _Bucket:
    capacity: float
    per_second: float
    tokens: float
    last: float

    def refill(self, now: float) -> None:
        self.tokens = min(self.capacity, self.tokens + (now - self.last) * self.per_second)
        self.last = now

    def wait(self) -> float:
        """Seconds until one token is available (0 when one is)."""
        return 0.0 if self.tokens >= 1.0 else (1.0 - self.tokens) / self.per_second


class RateLimiter:
    def __init__(
        self,
        limits: Limits,
        clock: Callable[[], float] = time.monotonic,
        *,
        max_clients: int = 10_000,
    ) -> None:
        self._limits = limits
        self._clock = clock
        self._max = max_clients
        self._clients: OrderedDict[str, dict[str, _Bucket]] = OrderedDict()

    def __len__(self) -> int:
        return len(self._clients)

    def _buckets(self, client: str, now: float) -> dict[str, _Bucket]:
        found = self._clients.get(client)
        if found is not None:
            self._clients.move_to_end(client)
            return found
        lim = self._limits

        def bucket(n: int, seconds: int) -> _Bucket:
            return _Bucket(capacity=n, per_second=n / seconds, tokens=n, last=now)

        made = {
            "route_minute": bucket(lim.route_per_minute, 60),
            "route_hour": bucket(lim.route_per_hour, 3600),
            "other_minute": bucket(lim.other_per_minute, 60),
            "other_hour": bucket(lim.other_per_hour, 3600),
        }
        self._clients[client] = made
        while len(self._clients) > self._max:
            self._clients.popitem(last=False)  # the least recently seen client
        return made

    def check(self, client: str, kind: Kind) -> int | None:
        """None when the request may go ahead; otherwise the whole seconds to wait."""
        now = self._clock()
        buckets = self._buckets(client, now)
        names = (
            ("route_minute", "route_hour") if kind == "route" else ("other_minute", "other_hour")
        )
        chosen = [buckets[n] for n in names]
        for b in chosen:
            b.refill(now)
        wait = max(b.wait() for b in chosen)
        if wait > 0:
            return max(1, math.ceil(wait))  # a refused request uses no tokens
        for b in chosen:
            b.tokens -= 1.0
        return None


def client_id(
    forwarded_for: str | None,
    peer: str | None,
    *,
    trusted_hops: int = 0,
    client_header: str | None = None,
) -> str:
    """The client, for the request limits.

    - ``client_header``: the value of a header the host's edge sets and overwrites (such as
      ``CF-Connecting-IP``), when configured and present.
    - Else the entry of ``X-Forwarded-For`` that is ``trusted_hops`` places from the right:
      the host's proxies append their own entries after the client's, and entries further
      left are whatever the client sent, so they cannot be trusted (review round 1). With
      ``trusted_hops=0`` that is the last entry.
    - Else the connection's address.

    On Render, the last entry turned out to vary per request (2026-12-15), so the setting
    comes from what the host is seen to send (research R7)."""
    if client_header:
        value = client_header.strip()
        if value:
            return value
    if forwarded_for:
        entries = [e.strip() for e in forwarded_for.split(",")]
        index = len(entries) - 1 - trusted_hops
        if index >= 0 and entries[index]:
            return entries[index]
    return peer or "unknown"

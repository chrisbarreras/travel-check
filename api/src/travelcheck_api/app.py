"""The Travel Check API (specs/006-risk-api contracts/api.md)."""

from __future__ import annotations

import gzip
import hashlib
import json
import logging
import re
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from flight_pipeline.api_models import (
    TRANSFER_MAX_MIN,
    TRANSFER_MIN_MIN,
    AirportList,
    ApiError,
    ApiItinerary,
    ApiRoute,
    ErrorKind,
    Health,
    Lookup,
    PairCoverage,
    RouteList,
    SmallSample,
    SmallSamples,
    TransferRate,
    TwoStopLookup,
    TwoStopRoute,
)
from flight_pipeline.fallbacks import PARAMETERS, small_sample
from starlette.exceptions import HTTPException as StarletteHTTPException

from travelcheck_api.limits import Kind, RateLimiter, client_id
from travelcheck_api.lookup import LookupError_, lookup, parse_date, parse_flights
from travelcheck_api.rates import transfer_rate
from travelcheck_api.settings import Settings
from travelcheck_api.store import Store, StoreError
from travelcheck_api.two_stop import parse_three, trip_lookup, trip_route

log = logging.getLogger("travelcheck_api")

NO_STORE = {"Cache-Control": "no-store"}
CACHED = "public, max-age=3600"
_ROUTE_ID = re.compile(r"^([A-Z0-9]{3})-([A-Z0-9]{3})$")
# A route document: the requests the hourly limit is for.
_DOCUMENT_PATH = re.compile(r"^/v1/routes/[^/]+$")
PAIR_MESSAGE = "Pairs look like LIT-SEA: two airport codes joined by a hyphen."
ROUTE_ERRORS: dict[int | str, dict[str, object]] = {
    400: {"model": ApiError},
    404: {"model": ApiError},
    429: {"model": ApiError},
    503: {"model": ApiError},
}


def accepts_gzip(header: str) -> bool:
    """Whether an Accept-Encoding header accepts gzip: an explicit ``gzip`` entry decides,
    else ``*``; ``q=0`` refuses (parameter names compared case-insensitively)."""
    quality: dict[str, float] = {}
    for part in header.split(","):
        name, *params = (p.strip() for p in part.split(";"))
        q = 1.0
        for param in params:
            key, _, value = param.partition("=")
            if key.strip().lower() == "q":
                try:
                    q = float(value)
                except ValueError:
                    q = 0.0
        if name:
            quality[name.lower()] = q
    if "gzip" in quality:
        return quality["gzip"] > 0
    return quality.get("*", 0.0) > 0


def error(
    status: int,
    kind: ErrorKind,
    message: str,
    *,
    reverse_route_id: str | None = None,
    retry_after_s: int | None = None,
) -> JSONResponse:
    """An ``ApiError`` response; errors are never cached."""
    body = ApiError(
        error=kind,
        message=message,
        reverse_route_id=reverse_route_id,
        retry_after_s=retry_after_s,
    )
    headers = dict(NO_STORE)
    if retry_after_s is not None:
        headers["Retry-After"] = str(retry_after_s)
    return JSONResponse(body.model_dump(mode="json"), status_code=status, headers=headers)


def create_app(settings: Settings | None = None) -> FastAPI:
    """The app. ``settings`` defaults to the environment (``Settings.from_env``); uvicorn
    runs it with ``--factory travelcheck_api.app:create_app``."""
    resolved = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        app.state.settings = resolved
        app.state.store = None
        try:
            app.state.store = Store.open(resolved.database)
        except StoreError as exc:
            log.error("database failed its startup checks: %s", exc)
        yield
        if app.state.store is not None:
            app.state.store.close()

    app = FastAPI(
        title="Travel Check API",
        version="1.0.0",
        summary="Connection feasibility for every built one-stop itinerary (read-only).",
        lifespan=lifespan,
    )

    limiter = RateLimiter(resolved.limits)

    @app.middleware("http")
    async def limit(  # pyright: ignore[reportUnusedFunction]
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Route documents and other data requests have their own limits; health has none
        (FR-011, research R7)."""
        path = request.url.path
        if path.startswith("/v1/") and path != "/v1/health":
            kind: Kind = "route" if _DOCUMENT_PATH.match(path) else "other"
            peer = request.client.host if request.client else None
            client = client_id(
                request.headers.get("x-forwarded-for"),
                peer,
                trusted_hops=resolved.trusted_hops,
                client_header=(
                    request.headers.get(resolved.client_header) if resolved.client_header else None
                ),
            )
            wait = limiter.check(client, kind)
            if wait is not None:
                return error(
                    429,
                    "too_many_requests",
                    f"Too many requests: please wait {wait} seconds.",
                    retry_after_s=wait,
                )
        return await call_next(request)

    @app.middleware("http")
    async def version_header(  # pyright: ignore[reportUnusedFunction]
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        store: Store | None = request.app.state.store
        if store is not None:
            response.headers["X-Data-Version"] = store.meta.data_version.header()
        return response

    @app.middleware("http")
    async def head_as_get(  # pyright: ignore[reportUnusedFunction]
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """HEAD answers as GET would, without the body (contracts/api.md: GET and HEAD)."""
        if request.method != "HEAD":
            return await call_next(request)
        request.scope["method"] = "GET"
        response = await call_next(request)
        # The length a GET would send (RFC 9110), not the empty body's.
        length = response.headers.get("content-length")
        out = Response(status_code=response.status_code, headers=dict(response.headers))
        if length is not None:
            out.headers["content-length"] = length
        return out

    # Outermost, so preflight requests are answered before anything else (FR-013).
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(resolved.allowed_origins),
        allow_methods=["GET", "HEAD"],
        allow_headers=[],
        expose_headers=["X-Data-Version", "Retry-After"],
        max_age=3600,
    )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(  # pyright: ignore[reportUnusedFunction]
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        if exc.status_code == 405:
            return error(405, "bad_request", "Only GET and HEAD requests are supported.")
        return error(404, "not_found", "There is nothing at this address.")

    @app.exception_handler(RequestValidationError)
    async def bad_request(  # pyright: ignore[reportUnusedFunction]
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return error(400, "bad_request", "The request is not valid.")

    def ready(request: Request) -> Store | JSONResponse:
        store: Store | None = request.app.state.store
        if store is None:
            return error(503, "starting", "The data service is starting.")
        return store

    def resolve(store: Store, raw: str) -> str | JSONResponse:
        """The canonical covered route id, or the error response (FR-010)."""
        route_id = raw.upper()
        m = _ROUTE_ID.fullmatch(route_id)
        if m is None or m.group(1) == m.group(2):
            return error(
                400,
                "bad_request",
                "Route ids look like LIT-LGA: two airport codes joined by a hyphen.",
            )
        if store.exists(route_id):
            return route_id
        reverse = f"{m.group(2)}-{m.group(1)}"
        if store.exists(reverse):
            return error(
                404,
                "reverse_covered",
                f"Only the other direction, {reverse}, has covered one-stop itineraries "
                "in the data period.",
                reverse_route_id=reverse,
            )
        p = store.meta.period
        return error(
            404,
            "not_covered",
            "No one-stop itinerary on this route is covered in the data period "
            f"({p.start:%B %Y} to {p.end:%B %Y}).",
        )

    def json_bytes(request: Request, body: bytes | None, gz: bytes | None, etag: str) -> Response:
        """Cached JSON, sent compressed when the client accepts gzip. A stored document is
        sent as stored (``gz``), decompressed only for a client that does not accept gzip."""
        headers = {"Cache-Control": CACHED, "ETag": f'"{etag}"', "Vary": "Accept-Encoding"}
        zipped = accepts_gzip(request.headers.get("accept-encoding", ""))
        if zipped:
            headers["ETag"] = f'"{etag}-gz"'  # each representation has its own tag
        # A revalidation of the same representation (the page fetches with "no-cache"):
        # 304 without a body (specs/007 contracts/api.md).
        asked = {t.strip() for t in request.headers.get("if-none-match", "").split(",")}
        if headers["ETag"] in asked or f"W/{headers['ETag']}" in asked:
            return Response(status_code=304, headers=headers)
        if zipped:
            headers["Content-Encoding"] = "gzip"
            data = gz if gz is not None else gzip.compress(body or b"", compresslevel=6, mtime=0)
            return Response(data, media_type="application/json", headers=headers)
        plain = body if body is not None else gzip.decompress(gz or b"")
        return Response(plain, media_type="application/json", headers=headers)

    @app.get("/v1/routes", response_model=RouteList, responses=ROUTE_ERRORS)
    def routes(request: Request) -> Response:  # pyright: ignore[reportUnusedFunction]
        store = ready(request)
        if isinstance(store, JSONResponse):
            return store
        body = (
            RouteList(
                data_version=store.meta.data_version,
                period=store.meta.period,
                routes=store.covered_routes(),
            )
            .model_dump_json()
            .encode()
        )
        return json_bytes(request, body, None, hashlib.sha256(body).hexdigest())

    @app.get("/v1/routes/{route_id}", response_model=ApiRoute, responses=ROUTE_ERRORS)
    def route(request: Request, route_id: str) -> Response:  # pyright: ignore[reportUnusedFunction]
        store = ready(request)
        if isinstance(store, JSONResponse):
            return store
        resolved = resolve(store, route_id)
        if isinstance(resolved, JSONResponse):
            return resolved
        entry = store.entry(resolved)
        if entry is None:  # pragma: no cover - exists() said it is there
            return error(404, "not_found", "There is nothing at this address.")
        gz, sha = entry
        return json_bytes(request, None, gz, sha)

    @app.get(
        "/v1/routes/{route_id}/itineraries/{itinerary_id}",
        response_model=ApiItinerary,
        responses=ROUTE_ERRORS,
    )
    def itinerary(  # pyright: ignore[reportUnusedFunction]
        request: Request, route_id: str, itinerary_id: str
    ) -> Response:
        store = ready(request)
        if isinstance(store, JSONResponse):
            return store
        found = find_itinerary(store, route_id, itinerary_id)
        if isinstance(found, JSONResponse):
            return found
        doc, it = found
        body = json.dumps(
            {
                "data_version": doc["data_version"],
                "route_id": doc["route"]["route_id"],
                "period": doc["route"]["period"],
                "itinerary": it,
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
        return json_bytes(request, body, None, hashlib.sha256(body).hexdigest())

    def find_itinerary(
        store: Store, route_id: str, itinerary_id: str
    ) -> tuple[dict[str, Any], dict[str, Any]] | JSONResponse:
        """The route document and one of its itineraries, or the error response."""
        resolved = resolve(store, route_id)
        if isinstance(resolved, JSONResponse):
            return resolved
        data = store.document(resolved)
        doc: dict[str, Any] = json.loads(data) if data is not None else {}
        for it in doc.get("route", {}).get("itineraries", []):
            if it["itinerary_id"] == itinerary_id:
                return doc, it
        return error(404, "not_found", f"No itinerary {itinerary_id} on {resolved}.")

    @app.get(
        "/v1/routes/{route_id}/itineraries/{itinerary_id}/rate",
        response_model=TransferRate,
        responses=ROUTE_ERRORS,
    )
    def rate(  # pyright: ignore[reportUnusedFunction]
        request: Request, route_id: str, itinerary_id: str, transfer: str | None = None
    ) -> Response:
        store = ready(request)
        if isinstance(store, JSONResponse):
            return store
        ascii_digits = transfer is not None and re.fullmatch(r"[0-9]{1,3}", transfer)
        minutes = int(transfer) if transfer is not None and ascii_digits else -1
        if not TRANSFER_MIN_MIN <= minutes <= TRANSFER_MAX_MIN:
            return error(
                400,
                "bad_request",
                f"transfer must be a whole number of minutes from {TRANSFER_MIN_MIN} to "
                f"{TRANSFER_MAX_MIN}.",
            )
        found = find_itinerary(store, route_id, itinerary_id)
        if isinstance(found, JSONResponse):
            return found
        doc, it = found
        a = store.meta.assumptions
        got = transfer_rate(
            it["daily"]["slack_min"],
            it["daily"]["outcome"],
            transfer_min=minutes,
            boarding_cutoff_min=a.boarding_cutoff_min,
            min_sample_days=a.min_sample_days,
        )
        body = (
            TransferRate(
                data_version=store.meta.data_version,
                route_id=doc["route"]["route_id"],
                itinerary_id=itinerary_id,
                transfer_min=minutes,
                boarding_cutoff_min=a.boarding_cutoff_min,
                paired_days=got.paired_days,
                count_feasible=got.count_feasible,
                status=got.status,
                rate=got.rate,
                period=store.meta.period,
                definition_key="connection_feasibility",
            )
            .model_dump_json()
            .encode()
        )
        return json_bytes(request, body, None, hashlib.sha256(body).hexdigest())

    airports_cache: dict[str, tuple[bytes, str]] = {}

    @app.get("/v1/airports", response_model=AirportList, responses=ROUTE_ERRORS)
    def airports(request: Request) -> Response:  # pyright: ignore[reportUnusedFunction]
        """Covered airports with cities and covered arrivals (specs/007 contracts/api.md),
        built once and then served from memory."""
        store = ready(request)
        if isinstance(store, JSONResponse):
            return store
        if "body" not in airports_cache:
            body = store.airport_list().model_dump_json().encode()
            airports_cache["body"] = (body, hashlib.sha256(body).hexdigest())
        body, sha = airports_cache["body"]
        return json_bytes(request, body, None, sha)

    @app.get("/v1/lookup", response_model=Lookup, responses=ROUTE_ERRORS)
    def lookup_flights(  # pyright: ignore[reportUnusedFunction]
        request: Request, flights: str | None = None, date: str | None = None
    ) -> Response:
        """Covered itineraries by flight number (specs/007 contracts/api.md)."""
        store = ready(request)
        if isinstance(store, JSONResponse):
            return store
        try:
            numbers = parse_flights(flights)
            day = parse_date(date)
        except LookupError_ as exc:
            return error(400, "bad_request", str(exc))
        body = lookup(store, numbers, day).model_dump_json().encode()
        return json_bytes(request, body, None, hashlib.sha256(body).hexdigest())

    @app.get(
        "/v1/routes/{route_id}/small-samples", response_model=SmallSamples, responses=ROUTE_ERRORS
    )
    def small_samples(request: Request, route_id: str) -> Response:  # pyright: ignore[reportUnusedFunction]
        """Small-sample counts of a route's thin itineraries, for browse rows (specs/008)."""
        store = ready(request)
        if isinstance(store, JSONResponse):
            return store
        resolved = resolve(store, route_id)
        if isinstance(resolved, JSONResponse):
            return resolved
        rows, _ = store.route_rows(resolved)
        params = store.meta.search or PARAMETERS
        items: dict[str, SmallSample] = {}
        for r in rows:
            if r["status"] != "insufficient_data":
                continue
            got = small_sample(int(r["count_feasible"]), int(r["paired_days"]), params)
            if got is not None:
                items[str(r["itinerary_id"])] = got
        body = (
            SmallSamples(
                data_version=store.meta.data_version,
                route_id=resolved,
                parameters=params,
                items=items,
            )
            .model_dump_json()
            .encode()
        )
        return json_bytes(request, body, None, hashlib.sha256(body).hexdigest())

    @app.get("/v1/coverage/{pair}", response_model=PairCoverage, responses=ROUTE_ERRORS)
    def coverage(request: Request, pair: str) -> Response:  # pyright: ignore[reportUnusedFunction]
        """What is covered between two airports in each direction (specs/008 US4)."""
        store = ready(request)
        if isinstance(store, JSONResponse):
            return store
        m = _ROUTE_ID.fullmatch(pair.upper())
        if m is None or m.group(1) == m.group(2):
            return error(400, "bad_request", PAIR_MESSAGE)
        origin, dest = m.group(1), m.group(2)
        from_origin, to_dest = store.pair_hubs(origin, dest)
        body = (
            PairCoverage(
                data_version=store.meta.data_version,
                origin=origin,
                dest=dest,
                covered=store.exists(f"{origin}-{dest}"),
                reverse_covered=store.exists(f"{dest}-{origin}"),
                hubs_from_origin=from_origin,
                hubs_to_dest=to_dest,
            )
            .model_dump_json()
            .encode()
        )
        return json_bytes(request, body, None, hashlib.sha256(body).hexdigest())

    two_stop_airports_cache: dict[str, tuple[bytes, str]] = {}

    @app.get("/v1/two-stop/airports", response_model=AirportList, responses=ROUTE_ERRORS)
    def two_stop_airports(request: Request) -> Response:  # pyright: ignore[reportUnusedFunction]
        """The airports of two-stop trips (specs/010), in the shape of ``/v1/airports``."""
        store = ready(request)
        if isinstance(store, JSONResponse):
            return store
        if "body" not in two_stop_airports_cache:
            body = store.two_stop_airport_list().model_dump_json().encode()
            two_stop_airports_cache["body"] = (body, hashlib.sha256(body).hexdigest())
        body, sha = two_stop_airports_cache["body"]
        return json_bytes(request, body, None, sha)

    @app.get("/v1/two-stop/routes/{pair}", response_model=TwoStopRoute, responses=ROUTE_ERRORS)
    def two_stop_route(request: Request, pair: str) -> Response:  # pyright: ignore[reportUnusedFunction]
        """The covered two-stop trips between two airports; none is an empty list (specs/010)."""
        store = ready(request)
        if isinstance(store, JSONResponse):
            return store
        m = _ROUTE_ID.fullmatch(pair.upper())
        if m is None or m.group(1) == m.group(2):
            return error(400, "bad_request", PAIR_MESSAGE)
        body = trip_route(store, pair.upper()).model_dump_json().encode()
        return json_bytes(request, body, None, hashlib.sha256(body).hexdigest())

    @app.get("/v1/two-stop/lookup", response_model=TwoStopLookup, responses=ROUTE_ERRORS)
    def two_stop_lookup(  # pyright: ignore[reportUnusedFunction]
        request: Request, flights: str | None = None, date: str | None = None
    ) -> Response:
        """Covered two-stop trips by three flight numbers (specs/010 contracts/api.md)."""
        store = ready(request)
        if isinstance(store, JSONResponse):
            return store
        try:
            numbers = parse_three(flights)
            day = parse_date(date)
        except LookupError_ as exc:
            return error(400, "bad_request", str(exc))
        body = trip_lookup(store, numbers, day).model_dump_json().encode()
        return json_bytes(request, body, None, hashlib.sha256(body).hexdigest())

    @app.get("/v1/health", response_model=Health, responses={503: {"model": ApiError}})
    def health(request: Request) -> Response:  # pyright: ignore[reportUnusedFunction]
        store: Store | None = request.app.state.store
        if store is None:
            return error(503, "starting", "The data service is starting.")
        body = Health(
            status="ok",
            data_version=store.meta.data_version,
            built_at=store.meta.built_at,
            image_commit=resolved.image_commit,
        )
        return JSONResponse(body.model_dump(mode="json"), headers=NO_STORE)

    return app

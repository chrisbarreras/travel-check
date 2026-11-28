"""The Travel Check API (specs/006-risk-api contracts/api.md)."""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from flight_pipeline.api_models import ApiError, ErrorKind, Health
from starlette.exceptions import HTTPException as StarletteHTTPException

from travelcheck_api.settings import Settings
from travelcheck_api.store import Store, StoreError

log = logging.getLogger("travelcheck_api")

NO_STORE = {"Cache-Control": "no-store"}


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
    """The app. ``settings`` defaults to the environment (``Settings.from_env``)."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        resolved = settings or Settings.from_env()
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

    @app.middleware("http")
    async def version_header(  # pyright: ignore[reportUnusedFunction]
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        store: Store | None = request.app.state.store
        if store is not None:
            response.headers["X-Data-Version"] = store.meta.data_version.header()
        return response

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

    @app.get("/v1/health", response_model=Health, responses={503: {"model": ApiError}})
    def health(request: Request) -> Response:  # pyright: ignore[reportUnusedFunction]
        store: Store | None = request.app.state.store
        if store is None:
            return error(503, "starting", "The data service is starting.")
        body = Health(
            status="ok", data_version=store.meta.data_version, built_at=store.meta.built_at
        )
        return JSONResponse(body.model_dump(mode="json"), headers=NO_STORE)

    return app

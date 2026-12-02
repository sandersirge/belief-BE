"""Composition root for the BELIEF backend.

This module builds the FastAPI application and wires inbound adapters (HTTP
controllers) to the framework-free core usecase layer. It intentionally
contains no business logic of its own; see `core/belief` for that.

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team, those by Georg
Lumila and Ralf Andreas Vendel made with GitHub Copilot (auto mode, GPT-6)
assisting. The 503 handler for database outages added by Sander Sirge with
GitHub Copilot (Claude Opus 5.5, Dec 2026). See README.md#ai-usage.
"""

import asyncio
import contextlib
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from adapter.observability.belief_metrics import UNMATCHED_ROUTE, get_metrics
from adapter.web.belief.auth.auth_controller import router as auth_router
from adapter.web.belief.health.health_controller import router as health_router
from adapter.web.belief.posts.posts_controller import router as posts_router
from adapter.web.belief.posts.posts_realtime import post_events
from adapter.web.belief.posts.posts_websocket_controller import (
    router as posts_ws_router,
)
from application.composition import get_posts_repository
from application.config import (
    get_app_commit_timestamp,
    get_app_deployed_at,
    get_app_version,
    get_cors_origins,
    get_metrics_host,
    get_metrics_port,
    get_session_cookie_secure,
)
from application.telemetry import refresh_post_count, start_metrics_server


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Prepare storage and metrics before serving requests.

    Ensures account, session, post, and vote tables exist with a plain
    `CREATE TABLE IF NOT EXISTS`, not a migration tool — see `docs/design.md`
    for why that's the right amount of tooling for now. Then serves
    Prometheus metrics on their own loopback-only port until shutdown.
    """
    get_posts_repository().ensure_schema()  # pragma: no cover
    metrics_server = start_metrics_server(  # pragma: no cover
        get_metrics_host(), get_metrics_port()
    )
    get_metrics().initialize_series()  # pragma: no cover
    post_count_task = asyncio.create_task(  # pragma: no cover
        refresh_post_count(get_metrics(), get_posts_repository().count_posts)
    )
    get_metrics().record_build(  # pragma: no cover
        get_app_version(), get_app_deployed_at(), get_app_commit_timestamp()
    )
    try:  # pragma: no cover
        post_events.start(get_posts_repository())
        yield
    finally:  # pragma: no cover
        try:
            await post_events.shutdown()
        finally:
            post_count_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await post_count_task
            metrics_server.shutdown()


app = FastAPI(
    title="BELIEF Backend",
    version="0.1.0",
    description="BELIEF backend with accounts, posts, and live feed updates.",
    lifespan=lifespan,
    # FastAPI's built-in OpenTelemetry support records the standard HTTP
    # duration histogram and active-requests gauge through the global meter
    # provider installed in `lifespan`. Tracing and log export are not set up.
    telemetry={
        "metrics": True,
        "tracing": False,
        "logs": False,
        "operation_spans": False,
    },
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def validate_mutation_origin(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    """Reject cross-origin state changes to protect cookie-authenticated routes."""
    if (
        request.url.path.startswith("/auth/")
        and get_session_cookie_secure()
        and request.headers.get("x-forwarded-proto", "").lower() != "https"
    ):
        response: Response = JSONResponse(
            status_code=403, content={"detail": "HTTPS is required for authentication"}
        )
    elif (
        request.method in {"POST", "PUT", "PATCH", "DELETE"}
        and (origin := request.headers.get("origin")) is not None
        and origin not in get_cors_origins()
    ):
        response = JSONResponse(
            status_code=403, content={"detail": "Origin not allowed"}
        )
    else:
        response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.middleware("http")
async def record_request_metrics(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    """Record latency, traffic and 5xx errors per HTTP request.

    Registered last, so it is the outermost middleware and also measures
    requests the origin check rejects. The route label is read after the
    request is handled, because routing fills `scope["route"]` on the way in.
    WebSocket connections are not HTTP requests and are not recorded here.
    """
    started = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    finally:
        route = getattr(request.scope.get("route"), "path", None) or UNMATCHED_ROUTE
        get_metrics().record_request(
            route, request.method, status_code, time.perf_counter() - started
        )


app.include_router(auth_router)
app.include_router(health_router)
app.include_router(posts_router)
app.include_router(posts_ws_router)


@app.exception_handler(psycopg.OperationalError)
async def database_unavailable(_request: Request, _error: Exception) -> Response:
    """Answer 503 instead of 500 while the database cannot be reached.

    During a CloudNativePG failover the primary is gone for several seconds;
    connection failures then mean "try again shortly", not a bug.
    """
    return JSONResponse(
        status_code=503,
        content={"detail": "Database unavailable, try again shortly"},
        headers={"Retry-After": "5"},
    )

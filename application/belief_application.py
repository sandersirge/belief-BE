"""Composition root for the BELIEF backend.

This module builds the FastAPI application and wires inbound adapters (HTTP
controllers) to the framework-free core usecase layer. It intentionally
contains no business logic of its own; see `core/belief` for that.

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team, those by Georg
Lumila and Ralf Andreas Vendel made with GitHub Copilot (auto mode, GPT-6)
assisting. The 503 handler for database outages added by Sander Sirge with
GitHub Copilot (Claude Opus 5.5, Dec 2026). Request tracing (week 14) added by
Ralf Andreas Vendel with Claude (Anthropic, Dec 2026). The exposed
`X-Next-Cursor` header added by Sander Sirge with Claude Code (Claude Opus 5.5,
Dec 2026). See README.md#ai-usage.
"""

import asyncio
import contextlib
import time
from collections.abc import AsyncIterator, MutableMapping
from contextlib import asynccontextmanager
from typing import Any

import psycopg
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from adapter.db.beliefdb.connection import close_pool, pool_stats, request_deadline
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
    get_tracing_enabled,
)
from application.schema_setup import create_schema_until_ready, get_schema_state
from application.telemetry import (
    refresh_post_count,
    start_metrics_server,
    start_tracing,
    stop_tracing,
)

# Kubernetes calls the probes every few seconds; as traces they would hide the
# requests users make. A WebSocket connection's span would last as long as the
# connection, minutes or hours, and skew the latency overview. /metrics is
# served on its own port, outside FastAPI.
UNTRACED_PATHS = frozenset({"/healthz", "/readyz", "/health", "/ws/posts"})


def is_untraced(scope: MutableMapping[str, Any]) -> bool:
    """Return True for probes and the live feed, which FastAPI then does not trace."""
    return scope.get("path") in UNTRACED_PATHS


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Prepare storage and metrics before serving requests.

    Starts request tracing when the environment configures an OTLP endpoint
    (staging and production). Ensures account, session, post, and vote tables
    exist with a plain `CREATE TABLE IF NOT EXISTS`, not a migration tool — see
    `docs/design.md` for why that's the right amount of tooling for now. The
    schema is created by a background task that retries until the database
    answers, so the pod starts even without one and stays NotReady meanwhile
    (`application/schema_setup.py`). Then serves Prometheus metrics on their
    own loopback-only port until shutdown.
    """
    tracer_provider = (  # pragma: no cover
        start_tracing() if get_tracing_enabled() else None
    )
    get_metrics().watch_schema(get_schema_state().is_ready)  # pragma: no cover
    get_metrics().watch_pool(pool_stats)  # pragma: no cover
    schema_task = asyncio.create_task(  # pragma: no cover
        create_schema_until_ready(
            get_posts_repository().ensure_schema, get_schema_state()
        )
    )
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
            for task in (post_count_task, schema_task):
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
            metrics_server.shutdown()
            # Last of the database users above, so none of them waits on a closed pool.
            close_pool()
            if tracer_provider is not None:
                stop_tracing(tracer_provider)


app = FastAPI(
    title="BELIEF Backend",
    version="0.1.0",
    description="BELIEF backend with accounts, posts, and live feed updates.",
    lifespan=lifespan,
    # FastAPI's built-in OpenTelemetry support creates one SERVER span per
    # request through the global tracer provider (a no-op until `start_tracing`
    # installs it); probes are not traced. Its built-in HTTP metrics are off:
    # they would duplicate our own latency and traffic metrics, which the SLOs,
    # dashboards and autoscaler use (week 14). Log export is not set up.
    telemetry={
        "metrics": False,
        "tracing": True,
        "logs": False,
        "operation_spans": False,
        "auto_configure": False,
        "exclude": is_untraced,
    },
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # The posts feed returns its next-page cursor in a header the frontend reads.
    expose_headers=["X-Next-Cursor"],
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
async def limit_database_time(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    """Give each HTTP request one deadline for all its database work.

    `REQUEST_BUDGET_S` from the start, no new database call or retry begins;
    the request then answers 503. WebSocket connections are not HTTP requests
    and keep no deadline.
    """
    with request_deadline():
        return await call_next(request)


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

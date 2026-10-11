"""Composition root for the BELIEF backend.

This module builds the FastAPI application and wires inbound adapters (HTTP
controllers) to the framework-free core usecase layer. It intentionally
contains no business logic of its own; see `core/belief` for that.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from adapter.web.belief.auth.auth_controller import router as auth_router
from adapter.web.belief.health.health_controller import router as health_router
from adapter.web.belief.posts.posts_controller import router as posts_router
from adapter.web.belief.posts.posts_websocket_controller import (
    router as posts_ws_router,
)
from application.composition import get_posts_repository
from application.config import get_cors_origins, get_session_cookie_secure


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Ensure account, session, post, and vote tables exist before serving requests.

    A plain `CREATE TABLE IF NOT EXISTS`, not a migration tool — see
    `docs/design.md` for why that's the right amount of tooling for now.
    """
    get_posts_repository().ensure_schema()  # pragma: no cover
    yield  # pragma: no cover


app = FastAPI(
    title="BELIEF Backend",
    version="0.1.0",
    description="BELIEF backend with accounts, posts, and live feed updates.",
    lifespan=lifespan,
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
        return JSONResponse(
            status_code=403, content={"detail": "HTTPS is required for authentication"}
        )
    origin = request.headers.get("origin")
    if (
        request.method in {"POST", "PUT", "PATCH", "DELETE"}
        and origin is not None
        and origin not in get_cors_origins()
    ):
        return JSONResponse(status_code=403, content={"detail": "Origin not allowed"})
    return await call_next(request)


app.include_router(auth_router)
app.include_router(health_router)
app.include_router(posts_router)
app.include_router(posts_ws_router)

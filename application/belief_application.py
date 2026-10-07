"""Composition root for the BELIEF backend.

This module builds the FastAPI application and wires inbound adapters (HTTP
controllers) to the framework-free core usecase layer. It intentionally
contains no business logic of its own; see `core/belief` for that.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from adapter.web.belief.health.health_controller import router as health_router
from adapter.web.belief.posts.posts_controller import router as posts_router
from application.composition import get_posts_repository
from application.config import get_cors_origins, get_upload_dir


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Ensure the `posts` table exists before the app serves any requests.

    A plain `CREATE TABLE IF NOT EXISTS`, not a migration tool — see
    `docs/design.md` for why that's the right amount of tooling for now.
    """
    get_posts_repository().ensure_schema()  # pragma: no cover
    yield  # pragma: no cover


app = FastAPI(
    title="BELIEF Backend",
    version="0.1.0",
    description="Minimal backend service for the BELIEF project.",
    lifespan=lifespan,
)

_upload_dir = Path(get_upload_dir())
_upload_dir.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=_upload_dir), name="uploads")

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(posts_router)

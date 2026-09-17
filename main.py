"""Composition root for the BELIEF backend.

This module builds the FastAPI application and wires inbound adapters (HTTP
routers) to the framework-free domain layer. It intentionally contains no
business logic of its own; see `app/domain` for that.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.adapters.inbound.http.health_router import router as health_router
from app.adapters.inbound.http.posts_router import router as posts_router

app = FastAPI(
    title="BELIEF Backend",
    version="0.1.0",
    description="Minimal backend service for the BELIEF project.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(posts_router)

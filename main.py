"""Entrypoint for the BELIEF backend.

Thin re-export: the actual FastAPI app assembly (composition root, lifespan,
router registration) lives in `application/belief_application.py`. This
module exists only so `uvicorn main:app` keeps working from the repo root.
"""

from application.belief_application import app

__all__ = ["app"]

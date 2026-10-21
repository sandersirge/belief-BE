"""Entrypoint for the BELIEF backend.

Thin re-export: the actual FastAPI app assembly (composition root, lifespan,
router registration) lives in `application/belief_application.py`. This
module exists only so `uvicorn main:app` keeps working from the repo root.

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team, those by Ralf
Andreas Vendel made with GitHub Copilot (auto mode, GPT-6) assisting. See
README.md#ai-usage.
"""

from application.belief_application import app

__all__ = ["app"]

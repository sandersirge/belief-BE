"""Smoke tests: verify an already-running instance of the app responds correctly.

Unlike unit/integration tests, these do not import the app or use FastAPI's
``TestClient`` — they make real HTTP requests over the network against
``BASE_URL``, so they only pass if a live process is already serving
traffic (e.g. `uvicorn main:app` running locally, or a deployed environment).

Run with the app already running:

    python -m pytest tests/smoke -m smoke

Point at a non-default target with the ``BASE_URL`` environment variable,
e.g. ``BASE_URL=https://staging.example.com``.

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team. See
README.md#ai-usage.
"""

import os

import httpx
import pytest

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8000")

pytestmark = pytest.mark.smoke


def test_health_smoke_returns_ok() -> None:
    """GET /health on a running instance returns 200 and the expected body."""
    response = httpx.get(f"{BASE_URL}/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize("path", ["/healthz", "/readyz"])
def test_probe_endpoints_smoke_return_ok(path: str) -> None:
    """The liveness and readiness endpoints answer 200 on a healthy instance."""
    response = httpx.get(f"{BASE_URL}{path}")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

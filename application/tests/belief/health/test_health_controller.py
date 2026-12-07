# AI assistance: developed by the team: Sander Sirge's changes made with Claude
# (Anthropic) and those by Ralf Andreas Vendel with GitHub Copilot (auto mode, GPT-6)
# assisting, then reviewed and tested by the team. See README.md#ai-usage.
#
import asyncio
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import create_autospec

import anyio
import anyio.to_thread
import httpx
import pytest
from fastapi.testclient import TestClient

from application.belief_application import app
from application.composition import get_readiness_check_usecase
from core.belief.health.readiness_check_usecase import ReadinessCheckUsecase

client = TestClient(app)


@pytest.fixture
def database_reachable() -> Iterator[list[bool]]:
    """Override readiness; set `[0]` to choose whether the database is up."""
    state = [True]
    usecase = create_autospec(ReadinessCheckUsecase, instance=True)
    usecase.execute.side_effect = lambda: state[0]
    app.dependency_overrides[get_readiness_check_usecase] = lambda: usecase
    yield state
    app.dependency_overrides.pop(get_readiness_check_usecase)


def test_health_endpoint_returns_ok():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_healthz_returns_ok_without_touching_the_database(
    database_reachable: list[bool],
):
    database_reachable[0] = False

    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.usefixtures("database_reachable")
def test_readyz_returns_ok_when_the_database_answers():
    response = client.get("/readyz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_returns_503_when_the_database_is_down(
    database_reachable: list[bool],
):
    database_reachable[0] = False

    response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


def test_readyz_answers_while_the_request_threads_and_the_default_executor_are_busy():
    """An overloaded pod stays Ready: the probe waits for neither thread pool."""
    usecase = create_autospec(ReadinessCheckUsecase, instance=True)
    usecase.execute.return_value = True

    async def ready_usecase() -> ReadinessCheckUsecase:
        return usecase

    async def probe_while_busy() -> httpx.Response:
        # The last request thread is taken, as under overload.
        limiter = anyio.to_thread.current_default_thread_limiter()
        limiter.total_tokens = 1
        await limiter.acquire()
        # asyncio's default executor is busy too, as with many live-feed clients.
        loop = asyncio.get_running_loop()
        busy = ThreadPoolExecutor(max_workers=1)
        loop.set_default_executor(busy)
        release = threading.Event()
        blocked = loop.run_in_executor(None, release.wait)
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
                with anyio.fail_after(5):
                    return await c.get("/readyz")
        finally:
            release.set()
            await blocked
            limiter.release()

    app.dependency_overrides[get_readiness_check_usecase] = ready_usecase
    try:
        # A fresh event loop: this test replaces its default executor.
        response = asyncio.run(probe_while_busy())
    finally:
        app.dependency_overrides.pop(get_readiness_check_usecase)

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

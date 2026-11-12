# AI assistance: developed by the team: Sander Sirge's changes made with Claude
# (Anthropic) and those by Ralf Andreas Vendel with GitHub Copilot (auto mode, GPT-6)
# assisting, then reviewed and tested by the team. See README.md#ai-usage.
#
from collections.abc import Iterator
from unittest.mock import create_autospec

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

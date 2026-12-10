"""Tests for creating the schema in the background and for readiness waiting on it.

AI assistance: written by Sander Sirge with Claude Code (Claude Opus 5.5, Dec
2026). See README.md#ai-usage.
"""

import asyncio
import logging
from unittest.mock import MagicMock

import psycopg
import pytest

from application import schema_setup
from application.schema_setup import SchemaState, create_schema_until_ready
from core.belief.health.readiness_check_usecase import ReadinessCheckUsecase


@pytest.fixture
def pauses(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record the pauses between tries instead of waiting."""
    recorded: list[float] = []

    async def sleep(seconds: float) -> None:
        recorded.append(seconds)

    monkeypatch.setattr(schema_setup.asyncio, "sleep", sleep)
    return recorded


def run(ensure_schema: MagicMock, state: SchemaState, **kwargs: object) -> None:
    asyncio.run(create_schema_until_ready(ensure_schema, state, **kwargs))  # type: ignore[arg-type]


def test_a_reachable_database_makes_the_schema_ready_at_once(pauses: list[float]):
    state = SchemaState()
    ensure_schema = MagicMock()

    run(ensure_schema, state)

    ensure_schema.assert_called_once_with()
    assert state.is_ready()
    assert pauses == []


def test_an_unreachable_database_is_tried_again_with_growing_pauses(
    pauses: list[float],
):
    state = SchemaState()
    down = psycopg.OperationalError("connection refused")
    ensure_schema = MagicMock(side_effect=[down, down, down, None])

    run(ensure_schema, state, delays=(1, 2))

    assert ensure_schema.call_count == 4
    assert pauses == [1, 2, 2]  # the last pause repeats
    assert state.is_ready()


def test_a_bug_in_the_schema_is_logged_and_not_retried(
    pauses: list[float], caplog: pytest.LogCaptureFixture
):
    state = SchemaState()
    ensure_schema = MagicMock(side_effect=psycopg.ProgrammingError("syntax error"))

    with caplog.at_level(logging.ERROR, logger=schema_setup.__name__):
        run(ensure_schema, state)

    ensure_schema.assert_called_once_with()
    assert not state.is_ready()
    assert pauses == []
    assert "stays NotReady" in caplog.text


def test_readiness_waits_for_the_live_feed_listener():
    adapter = MagicMock()
    adapter.database_is_reachable.return_value = True
    listening = [False]
    usecase = ReadinessCheckUsecase(adapter, lambda: True, lambda: listening[0])

    assert usecase.execute() is False
    adapter.database_is_reachable.assert_not_called()

    listening[0] = True
    assert usecase.execute() is True


def test_readiness_waits_for_the_schema_before_pinging_the_database():
    state = SchemaState()
    adapter = MagicMock()
    adapter.database_is_reachable.return_value = True
    usecase = ReadinessCheckUsecase(adapter, state.is_ready)

    assert usecase.execute() is False
    adapter.database_is_reachable.assert_not_called()

    state.mark_ready()
    assert usecase.execute() is True

    adapter.database_is_reachable.return_value = False
    assert usecase.execute() is False


def test_the_lifespan_starts_without_a_database(monkeypatch: pytest.MonkeyPatch):
    """The app starts and answers /healthz 200 and /readyz 503 with no database.

    The live feed's listener runs for real, against a database that refuses
    every connection: an earlier version patched it out, which hid that it
    stopped the startup (staging hibernation test, 10 Dec 2026).
    """
    from fastapi.testclient import TestClient

    from adapter.db.beliefdb.posts import post_event_bus
    from adapter.web.belief.posts import posts_realtime
    from application import belief_application

    def no_database(*_args: object, **_kwargs: object) -> None:
        raise psycopg.OperationalError("connection refused")

    repository = MagicMock()
    repository.ensure_schema.side_effect = no_database
    repository.count_posts.side_effect = no_database
    monkeypatch.setattr(belief_application, "get_posts_repository", lambda: repository)
    listen_attempts = MagicMock(side_effect=no_database)
    monkeypatch.setattr(post_event_bus.psycopg, "connect", listen_attempts)
    monkeypatch.setattr(post_event_bus, "get_database_url", lambda: "postgresql://db")
    monkeypatch.setattr(post_event_bus, "_RECONNECT_DELAY_SECONDS", 0.05)
    monkeypatch.setattr(posts_realtime, "LISTENER_CONNECT_WAIT_S", 0.2)
    monkeypatch.setattr(
        belief_application, "start_metrics_server", lambda _host, _port: MagicMock()
    )
    state = SchemaState()
    monkeypatch.setattr(belief_application, "get_schema_state", lambda: state)

    with TestClient(belief_application.app) as client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/readyz").status_code == 503
        assert not state.is_ready()
        assert not belief_application.post_events.has_listened()

    assert repository.ensure_schema.called
    assert listen_attempts.call_count >= 2  # it kept retrying until shutdown
    # Shutdown stops the listener thread even though it never connected.
    assert belief_application.post_events._listener_thread is None

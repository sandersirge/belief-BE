"""Tests for the PostgreSQL post event transport.

AI assistance: written with GitHub Copilot (GPT-6) by Georg Lumila, then
reviewed and tested by the developer. The publishing tests moved to the
connection pool, and the reconnect pause test was added, by Sander Sirge with
Claude Code (Claude Opus 5.5, Dec 2026).
See README.md#ai-usage.
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Event
from types import SimpleNamespace
from unittest.mock import MagicMock

import psycopg

from adapter.db.beliefdb.posts import post_event_bus


def test_publish_post_event_sends_only_event_type_and_post_id(
    monkeypatch,
) -> None:
    connection = MagicMock()
    timeouts: list[float | None] = []

    @contextmanager
    def fake_get_connection(timeout: float | None = None) -> Iterator[MagicMock]:
        timeouts.append(timeout)
        yield connection

    monkeypatch.setattr(post_event_bus, "get_connection", fake_get_connection)

    post_event_bus.publish_post_event("post.updated", 42)

    assert timeouts == [2]
    sql, parameters = connection.execute.call_args.args
    assert sql == "SELECT pg_notify(%s, %s)"
    assert parameters[0] == "post_events"
    assert json.loads(parameters[1]) == {"event_type": "post.updated", "post_id": 42}
    assert len(parameters[1].encode("utf-8")) < 8000
    # Without the commit, returning the connection would roll the notification back.
    connection.commit.assert_called_once()


def test_publish_post_event_logs_and_continues_when_no_connection_is_free(
    monkeypatch, caplog
) -> None:
    @contextmanager
    def no_connection(**_options: object) -> Iterator[MagicMock]:
        raise psycopg.OperationalError("pool timeout")
        yield MagicMock()  # pragma: no cover

    monkeypatch.setattr(post_event_bus, "get_connection", no_connection)

    post_event_bus.publish_post_event("post.created", 1)

    assert "Unable to publish a post event" in caplog.text


def test_listener_dispatches_notification_and_uses_a_dedicated_connection(
    monkeypatch,
) -> None:
    connection = MagicMock()
    connection.notifies.return_value = iter(
        [
            SimpleNamespace(
                payload=json.dumps({"event_type": "post.created", "post_id": 7})
            )
        ]
    )
    connect = MagicMock()
    connect.return_value.__enter__.return_value = connection
    monkeypatch.setattr(post_event_bus.psycopg, "connect", connect)
    monkeypatch.setattr(post_event_bus, "get_database_url", lambda: "postgresql://db")
    stop_event = Event()
    ready_event = Event()
    received: list[tuple[str, int]] = []

    def receive(event_type: str, post_id: int) -> None:
        received.append((event_type, post_id))
        stop_event.set()

    post_event_bus.listen_for_post_events(receive, stop_event, ready_event)

    connect.assert_called_once_with(
        "postgresql://db",
        autocommit=True,
        connect_timeout=2,
        keepalives=1,
        keepalives_idle=10,
        keepalives_interval=5,
        keepalives_count=3,
    )
    connection.execute.assert_called_once_with("LISTEN post_events")
    connection.notifies.assert_called_once_with(timeout=1, stop_after=1)
    assert received == [("post.created", 7)]
    assert ready_event.is_set()


def test_listener_reconnects_after_database_connection_error(monkeypatch) -> None:
    connection = MagicMock()
    connection.notifies.return_value = iter(
        [
            SimpleNamespace(
                payload=json.dumps({"event_type": "post.updated", "post_id": 9})
            )
        ]
    )
    connect = MagicMock(
        side_effect=[
            post_event_bus.psycopg.OperationalError("connection lost"),
            connection,
        ]
    )
    connection.__enter__.return_value = connection
    connect.return_value.__enter__.return_value = connection
    monkeypatch.setattr(post_event_bus.psycopg, "connect", connect)
    monkeypatch.setattr(post_event_bus, "get_database_url", lambda: "postgresql://db")
    monkeypatch.setattr(post_event_bus, "_RECONNECT_DELAY_SECONDS", 0)
    stop_event = Event()
    ready_event = Event()
    received: list[tuple[str, int]] = []

    def receive(event_type: str, post_id: int) -> None:
        received.append((event_type, post_id))
        stop_event.set()

    post_event_bus.listen_for_post_events(receive, stop_event, ready_event)

    assert connect.call_count == 2
    assert received == [("post.updated", 9)]
    assert ready_event.is_set()


def test_listener_requests_feed_refresh_after_reconnecting(monkeypatch) -> None:
    first_connection = MagicMock()
    first_connection.__enter__.return_value = first_connection
    first_connection.notifies.side_effect = post_event_bus.psycopg.OperationalError(
        "connection lost"
    )
    second_connection = MagicMock()
    second_connection.__enter__.return_value = second_connection
    second_connection.notifies.return_value = iter(
        [
            SimpleNamespace(
                payload=json.dumps({"event_type": "post.updated", "post_id": 9})
            )
        ]
    )
    connect = MagicMock(side_effect=[first_connection, second_connection])
    monkeypatch.setattr(post_event_bus.psycopg, "connect", connect)
    monkeypatch.setattr(post_event_bus, "get_database_url", lambda: "postgresql://db")
    monkeypatch.setattr(post_event_bus, "_RECONNECT_DELAY_SECONDS", 0)
    stop_event = Event()
    ready_event = Event()
    received: list[tuple[str, int]] = []
    refreshes: list[None] = []

    def receive(event_type: str, post_id: int) -> None:
        received.append((event_type, post_id))
        stop_event.set()

    post_event_bus.listen_for_post_events(
        receive, stop_event, ready_event, lambda: refreshes.append(None)
    )

    assert connect.call_count == 2
    assert received == [("post.updated", 9)]
    assert refreshes == [None]


def test_listener_waits_longer_after_each_failed_try_and_starts_over(
    monkeypatch,
) -> None:
    lost = post_event_bus.psycopg.OperationalError("connection lost")
    listening = MagicMock()
    listening.__enter__.return_value = listening
    listening.notifies.side_effect = lost
    # Five failed tries, one LISTEN that is lost again, then one more failure.
    connect = MagicMock(side_effect=[lost] * 5 + [listening, lost])
    monkeypatch.setattr(post_event_bus.psycopg, "connect", connect)
    monkeypatch.setattr(post_event_bus, "get_database_url", lambda: "postgresql://db")
    ranges: list[tuple[float, float]] = []

    def longest(low: float, high: float) -> float:
        ranges.append((low, high))
        return high

    monkeypatch.setattr(post_event_bus.random, "uniform", longest)
    stop_event = MagicMock()
    pauses: list[float] = []
    stop_event.wait.side_effect = pauses.append
    stop_event.is_set.side_effect = lambda: len(pauses) == 7

    post_event_bus.listen_for_post_events(MagicMock(), stop_event, Event())

    assert pauses == [1, 2, 4, 5, 5, 1, 2]
    assert all(low == high / 2 for low, high in ranges)

"""Unit tests for the shared `get_connection()` helper.

AI assistance: the `lock_timeout` test updated by Sander Sirge with GitHub
Copilot (Claude Opus 5.5, Dec 2026). See README.md#ai-usage.
"""

from unittest.mock import MagicMock, call

import pytest

from adapter.db.beliefdb import connection as connection_module


def test_get_connection_uses_the_configured_url_and_always_closes(
    monkeypatch: pytest.MonkeyPatch,
):
    opened = MagicMock(name="connection")
    connect = MagicMock(return_value=opened)
    monkeypatch.setattr(connection_module.psycopg, "connect", connect)
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pw@db:5432/app")

    def run_failing_query() -> None:
        with connection_module.get_connection() as connection:
            assert connection is opened
            raise RuntimeError("query failed")

    with pytest.raises(RuntimeError, match="query failed"):
        run_failing_query()

    connect.assert_called_once_with("postgresql://user:pw@db:5432/app")
    opened.close.assert_called_once()


def test_get_connection_passes_a_connect_timeout(monkeypatch: pytest.MonkeyPatch):
    connect = MagicMock()
    monkeypatch.setattr(connection_module.psycopg, "connect", connect)
    monkeypatch.setenv("DATABASE_URL", "postgresql://db/app")

    with connection_module.get_connection(connect_timeout=1):
        pass

    connect.assert_called_once_with("postgresql://db/app", connect_timeout=1)


def test_lock_schema_takes_the_advisory_lock_then_limits_lock_waits():
    cursor = MagicMock()

    connection_module.lock_schema(cursor)

    assert cursor.execute.call_args_list == [
        call("SELECT pg_advisory_xact_lock(%s)", (connection_module.SCHEMA_LOCK_KEY,)),
        call("SET LOCAL lock_timeout = '5s'"),
    ]

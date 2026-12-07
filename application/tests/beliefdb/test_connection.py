"""Unit tests for the shared connection pool and `get_connection()` helper.

AI assistance: the `lock_timeout` test updated by Sander Sirge with GitHub
Copilot (Claude Opus 5.5, Dec 2026); the pool tests written by Sander Sirge
with Claude Code (Claude Opus 5.5, Dec 2026). See README.md#ai-usage.
"""

from collections.abc import Iterator
from unittest.mock import MagicMock, call

import psycopg
import pytest
from psycopg.pq import TransactionStatus
from psycopg_pool import ConnectionPool

from adapter.db.beliefdb import connection as connection_module


@pytest.fixture
def pool_class(monkeypatch: pytest.MonkeyPatch) -> Iterator[MagicMock]:
    """Replace `ConnectionPool` with a mock and start each test without a pool."""
    pool_class = MagicMock(name="ConnectionPool")
    pool_class.check_connection = ConnectionPool.check_connection
    monkeypatch.setattr(connection_module, "ConnectionPool", pool_class)
    monkeypatch.setattr(connection_module, "_pool", None)
    yield pool_class
    monkeypatch.setattr(connection_module, "_pool", None)


def borrowed(pool_class: MagicMock, status: TransactionStatus) -> MagicMock:
    """Make the mocked pool hand out a connection in this transaction state."""
    connection = MagicMock(name="connection")
    connection.info.transaction_status = status
    pool_class.return_value.getconn.return_value = connection
    return connection


def test_get_pool_opens_one_checked_pool_lazily_and_reuses_it(
    monkeypatch: pytest.MonkeyPatch, pool_class: MagicMock
):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pw@db:5432/app")
    monkeypatch.setenv("DB_POOL_MAX_SIZE", "7")

    first = connection_module.get_pool()
    second = connection_module.get_pool()

    assert first is second is pool_class.return_value
    pool_class.assert_called_once_with(
        "postgresql://user:pw@db:5432/app",
        min_size=2,
        max_size=7,
        timeout=connection_module.POOL_TIMEOUT_S,
        max_idle=connection_module.POOL_MAX_IDLE_S,
        kwargs={"connect_timeout": connection_module.CONNECT_TIMEOUT_S},
        check=ConnectionPool.check_connection,
        name="belief",
        open=False,
    )
    first.open.assert_called_once_with(wait=False)


def test_get_pool_never_goes_below_the_minimum_size(
    monkeypatch: pytest.MonkeyPatch, pool_class: MagicMock
):
    monkeypatch.setenv("DB_POOL_MAX_SIZE", "1")

    connection_module.get_pool()

    assert pool_class.call_args.kwargs["max_size"] == 2


def test_close_pool_closes_it_and_the_next_use_opens_a_new_one(pool_class: MagicMock):
    old = MagicMock(name="old pool")
    new = MagicMock(name="new pool")
    pool_class.side_effect = [old, new]

    connection_module.get_pool()
    connection_module.close_pool()
    connection_module.close_pool()  # A second close does nothing.

    old.close.assert_called_once()
    assert connection_module.get_pool() is new


def test_get_connection_rolls_back_what_was_not_committed_and_returns_it(
    pool_class: MagicMock,
):
    connection = borrowed(pool_class, TransactionStatus.INTRANS)

    def run_failing_query() -> None:
        with connection_module.get_connection() as borrowed_connection:
            assert borrowed_connection is connection
            raise RuntimeError("query failed")

    with pytest.raises(RuntimeError, match="query failed"):
        run_failing_query()

    pool_class.return_value.getconn.assert_called_once_with(None)
    connection.rollback.assert_called_once()
    pool_class.return_value.putconn.assert_called_once_with(connection)


def test_get_connection_leaves_a_committed_connection_alone(pool_class: MagicMock):
    connection = borrowed(pool_class, TransactionStatus.IDLE)

    with connection_module.get_connection(timeout=2):
        pass

    pool_class.return_value.getconn.assert_called_once_with(2)
    connection.rollback.assert_not_called()
    pool_class.return_value.putconn.assert_called_once_with(connection)


def test_get_connection_returns_a_broken_connection_for_the_pool_to_discard(
    pool_class: MagicMock,
):
    connection = borrowed(pool_class, TransactionStatus.INERROR)
    connection.rollback.side_effect = psycopg.OperationalError("connection lost")

    with connection_module.get_connection():
        pass

    pool_class.return_value.putconn.assert_called_once_with(connection)


def test_open_connection_bypasses_the_pool_and_always_closes(
    monkeypatch: pytest.MonkeyPatch, pool_class: MagicMock
):
    opened = MagicMock(name="connection")
    connect = MagicMock(return_value=opened)
    monkeypatch.setattr(connection_module.psycopg, "connect", connect)
    monkeypatch.setenv("DATABASE_URL", "postgresql://db/app")

    def run_failing_query() -> None:
        with connection_module.open_connection(1) as connection:
            assert connection is opened
            raise RuntimeError("query failed")

    with pytest.raises(RuntimeError, match="query failed"):
        run_failing_query()

    connect.assert_called_once_with("postgresql://db/app", connect_timeout=1)
    opened.close.assert_called_once()
    pool_class.assert_not_called()


def test_lock_schema_takes_the_advisory_lock_then_limits_lock_waits():
    cursor = MagicMock()

    connection_module.lock_schema(cursor)

    assert cursor.execute.call_args_list == [
        call("SELECT pg_advisory_xact_lock(%s)", (connection_module.SCHEMA_LOCK_KEY,)),
        call("SET LOCAL lock_timeout = '5s'"),
    ]

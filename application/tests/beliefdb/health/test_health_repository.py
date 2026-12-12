"""SQL-level tests for `HealthRepository` against a mocked connection.

AI assistance: the tests of the pool and its fallback written by Sander
Sirge with Claude Code (Claude Opus 5.5, Dec 2026). See README.md#ai-usage.
"""

from unittest.mock import MagicMock

import psycopg
import pytest
from psycopg_pool import PoolTimeout

from adapter.db.beliefdb import connection as connection_module
from adapter.db.beliefdb.health.repository.health_repository import HealthRepository
from testsupport.database import FakeDb


def test_ping_runs_a_time_limited_select_1(db: FakeDb):
    db.cursor.fetchone.return_value = (1,)

    assert HealthRepository().ping() is True
    assert db.statements() == ["SET LOCAL statement_timeout = '1s'", "SELECT 1"]


@pytest.mark.parametrize(
    "error", [psycopg.OperationalError("down"), psycopg.errors.QueryCanceled()]
)
def test_ping_reports_database_errors_as_not_ready(db: FakeDb, error: Exception):
    db.cursor.execute.side_effect = error

    assert HealthRepository().ping() is False


@pytest.fixture
def no_free_connection(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Make the pool time out, and return the mocked `psycopg.connect`."""
    pool = MagicMock(name="pool")
    pool.getconn.side_effect = PoolTimeout
    cursor = MagicMock(name="cursor")
    cursor.fetchone.return_value = (1,)
    opened = MagicMock(name="connection")
    opened.cursor.return_value.__enter__.return_value = cursor
    connect = MagicMock(return_value=opened)
    monkeypatch.setattr(connection_module, "get_pool", lambda: pool)
    monkeypatch.setattr(connection_module.psycopg, "connect", connect)
    monkeypatch.setenv("DATABASE_URL", "postgresql://db/app")
    return connect


def test_ping_opens_its_own_connection_when_requests_hold_the_pool(
    monkeypatch: pytest.MonkeyPatch, no_free_connection: MagicMock
):
    monkeypatch.setattr(connection_module, "_borrowed", 10)

    assert HealthRepository().ping() is True
    no_free_connection.assert_called_once_with("postgresql://db/app", connect_timeout=1)
    no_free_connection.return_value.close.assert_called_once()


def test_ping_is_not_ready_while_the_pool_has_no_working_connection(
    monkeypatch: pytest.MonkeyPatch, no_free_connection: MagicMock
):
    monkeypatch.setattr(connection_module, "_borrowed", 0)

    assert HealthRepository().ping() is False
    no_free_connection.assert_not_called()

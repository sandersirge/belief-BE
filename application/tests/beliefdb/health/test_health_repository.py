"""SQL-level tests for `HealthRepository` against a mocked connection.

AI assistance: the test that the check bypasses the pool written by Sander
Sirge with Claude Code (Claude Opus 5.5, Dec 2026). See README.md#ai-usage.
"""

from unittest.mock import MagicMock

import psycopg
import pytest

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


def test_ping_opens_its_own_connection_even_when_the_pool_is_exhausted(
    monkeypatch: pytest.MonkeyPatch,
):
    def exhausted_pool() -> None:
        raise AssertionError("the readiness check must not borrow from the pool")

    cursor = MagicMock(name="cursor")
    cursor.fetchone.return_value = (1,)
    opened = MagicMock(name="connection")
    opened.cursor.return_value.__enter__.return_value = cursor
    connect = MagicMock(return_value=opened)
    monkeypatch.setattr(connection_module, "get_pool", exhausted_pool)
    monkeypatch.setattr(connection_module.psycopg, "connect", connect)
    monkeypatch.setenv("DATABASE_URL", "postgresql://db/app")

    assert HealthRepository().ping() is True
    connect.assert_called_once_with("postgresql://db/app", connect_timeout=1)
    opened.close.assert_called_once()

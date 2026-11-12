"""SQL-level tests for `HealthRepository` against a mocked connection."""

import psycopg
import pytest

from adapter.db.beliefdb.health.repository.health_repository import HealthRepository
from testsupport.database import FakeDb


def test_ping_runs_a_time_limited_select_1(db: FakeDb):
    db.cursor.fetchone.return_value = (1,)

    assert HealthRepository().ping() is True
    assert db.statements() == ["SET statement_timeout = '1s'", "SELECT 1"]


@pytest.mark.parametrize(
    "error", [psycopg.OperationalError("down"), psycopg.errors.QueryCanceled()]
)
def test_ping_reports_database_errors_as_not_ready(db: FakeDb, error: Exception):
    db.cursor.execute.side_effect = error

    assert HealthRepository().ping() is False

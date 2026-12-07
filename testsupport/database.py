"""Mocked-connection fixture for the repository SQL tests.

The repositories open connections through `get_connection()`; this fixture
patches that helper in each repository module so tests run without any
database. Tests configure `db.cursor`'s `fetchone`/`fetchall`/`rowcount` with
the rows PostgreSQL would return, then assert the issued SQL, its parameters
and whether the transaction was committed.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from unittest.mock import MagicMock

import pytest
from psycopg import sql

from adapter.db.beliefdb.auth.repository import auth_repository
from adapter.db.beliefdb.health.repository import health_repository
from adapter.db.beliefdb.posts.repository import posts_repository


@dataclass
class FakeDb:
    """The mocked connection/cursor pair every repository call receives."""

    connection: MagicMock
    cursor: MagicMock

    def statements(self) -> list[str]:
        """Return every executed statement, with composed SQL rendered."""
        return [
            query.as_string() if isinstance(query, sql.Composable) else query
            for query, *_ in (call.args for call in self.cursor.execute.call_args_list)
        ]

    def params(self) -> list[tuple[object, ...] | None]:
        """Return the parameters passed alongside each executed statement."""
        return [
            call.args[1] if len(call.args) > 1 else None
            for call in self.cursor.execute.call_args_list
        ]


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> FakeDb:
    """Route repository connections to a fresh mocked connection."""
    cursor = MagicMock(name="cursor")
    cursor.fetchone.return_value = None
    cursor.fetchall.return_value = []
    connection = MagicMock(name="connection")
    connection.cursor.return_value.__enter__.return_value = cursor

    @contextmanager
    def fake_get_connection(*_args: object, **_options: object) -> Iterator[MagicMock]:
        yield connection

    for module in (posts_repository, auth_repository):
        monkeypatch.setattr(module, "get_connection", fake_get_connection)
    monkeypatch.setattr(health_repository, "open_connection", fake_get_connection)
    return FakeDb(connection=connection, cursor=cursor)

"""Shared PostgreSQL connectivity helper for the `adapter.db.beliefdb` repository
implementations.

Not subdomain-specific, so it lives directly under `adapter.db.beliefdb` rather
than nested in a `posts`/etc. folder.

AI assistance: `lock_schema` written by Ralf Andreas Vendel with Claude
(Anthropic, Nov 2026), then reviewed, run and tested by the developer. See
README.md#ai-usage.
"""

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg import Connection, Cursor

from application.config import get_database_url

# Advisory-lock key shared by every `ensure_schema()`. Any constant works as long
# as nothing else in the database uses it; this one spells "BELF" in ASCII.
SCHEMA_LOCK_KEY = 0x42454C46


@contextmanager
def get_connection(connect_timeout: int | None = None) -> Iterator[Connection]:
    """Open a PostgreSQL connection using the configured database URL.

    Args:
        connect_timeout: Seconds to wait for the connection; None keeps
            libpq's default (wait indefinitely). libpq raises values below 2
            to 2.

    Yields:
        Connection: An open psycopg connection, closed automatically on
        exit.
    """
    connection = (
        psycopg.connect(get_database_url())
        if connect_timeout is None
        else psycopg.connect(get_database_url(), connect_timeout=connect_timeout)
    )
    try:
        yield connection
    finally:
        connection.close()


def lock_schema(cursor: Cursor) -> None:
    """Serialize schema creation across backend pods, until this transaction ends.

    Several pods starting at once (two replicas, a rolling update) all run
    `ensure_schema()`. Concurrent `CREATE TABLE IF NOT EXISTS` statements can
    still fail with a duplicate-key error on PostgreSQL's catalog, so each
    schema transaction first takes a transaction-scoped advisory lock: the
    other pods wait, then find the tables already there. The lock is released
    automatically by the transaction's commit or rollback, also if the pod dies.

    Args:
        cursor: A cursor of the connection whose transaction creates the schema.
    """
    cursor.execute("SELECT pg_advisory_xact_lock(%s)", (SCHEMA_LOCK_KEY,))

"""Shared PostgreSQL connectivity helper for the `adapter.db.beliefdb` repository
implementations.

Not subdomain-specific, so it lives directly under `adapter.db.beliefdb` rather
than nested in a `posts`/etc. folder.

AI assistance: `lock_schema` written by Ralf Andreas Vendel with Claude
(Anthropic, Nov 2026), then reviewed, run and tested by the developer. Its
`lock_timeout` and `existing_indexes` added by Sander Sirge with GitHub
Copilot (Claude Opus 5.5, Dec 2026). See README.md#ai-usage.
"""

from collections.abc import Iterator, Sequence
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

    Once this pod holds it, the rest of the transaction gets a `lock_timeout`:
    a `CREATE INDEX` or `ALTER TABLE` waiting on a table lock would otherwise
    queue every request of the pods still serving behind it. A timeout fails
    this pod's start instead; it restarts and tries again, while the old pods
    keep serving.

    Args:
        cursor: A cursor of the connection whose transaction creates the schema.
    """
    cursor.execute("SELECT pg_advisory_xact_lock(%s)", (SCHEMA_LOCK_KEY,))
    cursor.execute("SET LOCAL lock_timeout = '5s'")


def existing_indexes(cursor: Cursor, names: Sequence[str]) -> set[str]:
    """Return which of these indexes already exist in the current schema.

    `CREATE INDEX IF NOT EXISTS` takes a `SHARE` lock on its table before it
    checks the name, blocking writes; `ensure_schema()` skips the statement for
    indexes listed here, so a normal pod start takes no table lock at all.

    Args:
        cursor: A cursor of the schema transaction.
        names: The index names to look for.

    Returns:
        set[str]: The names among `names` that exist.
    """
    cursor.execute(
        "SELECT indexname FROM pg_indexes "
        "WHERE schemaname = current_schema() AND indexname = ANY(%s)",
        (list(names),),
    )
    return {row[0] for row in cursor.fetchall()}

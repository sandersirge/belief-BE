"""Shared PostgreSQL connectivity helper for the `adapter.db.beliefdb` repository
implementations.

Not subdomain-specific, so it lives directly under `adapter.db.beliefdb` rather
than nested in a `posts`/etc. folder.

AI assistance: `lock_schema` written by Ralf Andreas Vendel with Claude
(Anthropic, Nov 2026), then reviewed, run and tested by the developer. Its
`lock_timeout` and `existing_indexes` added by Sander Sirge with GitHub
Copilot (Claude Opus 5.5, Dec 2026). The connection pool added by Sander
Sirge with Claude Code (Claude Opus 5.5, Dec 2026). See README.md#ai-usage.
"""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from threading import Lock

import psycopg
from psycopg import Connection, Cursor
from psycopg.pq import TransactionStatus
from psycopg_pool import ConnectionPool

from application.config import get_database_url, get_db_pool_max_size

# Advisory-lock key shared by every `ensure_schema()`. Any constant works as long
# as nothing else in the database uses it; this one spells "BELF" in ASCII.
SCHEMA_LOCK_KEY = 0x42454C46


# A new connection costs a TCP handshake and SCRAM password authentication on
# both sides; in the week 14 stepped test that happened for every query. The
# pool keeps connections open between requests instead.
POOL_MIN_SIZE = 2
# Seconds a request waits for a free pooled connection before it fails.
POOL_TIMEOUT_S = 10.0
# Seconds libpq waits when the pool opens a new connection.
CONNECT_TIMEOUT_S = 5
# Seconds an idle connection above the minimum stays open.
POOL_MAX_IDLE_S = 300.0

_pool: ConnectionPool | None = None
_pool_lock = Lock()


def get_pool() -> ConnectionPool:
    """Return this process's connection pool, opening it on first use.

    The pool is created lazily, after the lifespan has started tracing, so
    the psycopg instrumentation also wraps the pooled connections. It opens
    without waiting: connections are made in the background, and a request
    waits for one only if none is ready yet.

    Every connection is checked with an empty query when it is handed out.
    After a database failover the old connections are dead; the check drops
    them and the pool opens new ones, instead of failing one request each.

    Returns:
        ConnectionPool: The shared pool, open.
    """
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = ConnectionPool(
                get_database_url(),
                min_size=POOL_MIN_SIZE,
                max_size=max(POOL_MIN_SIZE, get_db_pool_max_size()),
                timeout=POOL_TIMEOUT_S,
                max_idle=POOL_MAX_IDLE_S,
                kwargs={"connect_timeout": CONNECT_TIMEOUT_S},
                check=ConnectionPool.check_connection,
                name="belief",
                open=False,
            )
            _pool.open(wait=False)
        return _pool


def close_pool() -> None:
    """Close the pool and its connections; the next `get_pool()` opens a new one."""
    global _pool
    with _pool_lock:
        pool, _pool = _pool, None
    if pool is not None:
        pool.close()


@contextmanager
def get_connection(timeout: float | None = None) -> Iterator[Connection]:
    """Borrow a connection from the pool, and give it back on exit.

    Works like the earlier connection per call: whatever the caller did not
    commit is rolled back, so a connection always goes back to the pool idle.

    Args:
        timeout: Seconds to wait for a free connection; None uses the pool's
            `POOL_TIMEOUT_S`. The wait ends in `PoolTimeout`, a
            `psycopg.OperationalError`.

    Yields:
        Connection: A pooled psycopg connection, outside any transaction.
    """
    pool = get_pool()
    connection = pool.getconn(timeout)
    try:
        yield connection
    finally:
        try:
            if connection.info.transaction_status != TransactionStatus.IDLE:
                connection.rollback()
        except psycopg.Error:
            pass  # A broken connection: the pool discards it.
        pool.putconn(connection)


@contextmanager
def open_connection(connect_timeout: int) -> Iterator[Connection]:
    """Open a connection of its own, outside the pool, and close it on exit.

    For the readiness check: borrowing from the pool would make the probe wait
    behind the requests when every pooled connection is busy, and an
    overloaded pod would go NotReady and push its load onto the others. A
    probe every few seconds makes the cost of a new connection negligible.

    Args:
        connect_timeout: Seconds libpq waits for the connection; values below
            2 count as 2.

    Yields:
        Connection: A new psycopg connection.
    """
    connection = psycopg.connect(get_database_url(), connect_timeout=connect_timeout)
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

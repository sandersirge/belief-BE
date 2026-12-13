"""Shared PostgreSQL connectivity helper for the `adapter.db.beliefdb` repository
implementations.

Not subdomain-specific, so it lives directly under `adapter.db.beliefdb` rather
than nested in a `posts`/etc. folder.

AI assistance: `lock_schema` written by Ralf Andreas Vendel with Claude
(Anthropic, Nov 2026), then reviewed, run and tested by the developer. Its
`lock_timeout` and `existing_indexes` added by Sander Sirge with GitHub
Copilot (Claude Opus 5.5, Dec 2026). The connection pool added by Sander
Sirge with Claude Code (Claude Opus 5.5, Dec 2026). The statement and lock
timeouts, the TCP timeouts, the request deadline and `retry_read` added by
Sander Sirge with Claude Code (Claude Opus 5.5, Dec 2026). See
README.md#ai-usage.
"""

import functools
import random
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from threading import Lock

import psycopg
from psycopg import Connection, Cursor, errors
from psycopg.pq import TransactionStatus
from psycopg_pool import ConnectionPool, PoolTimeout

from application.config import get_database_url, get_db_pool_max_size

# Advisory-lock key shared by every `ensure_schema()`. Any constant works as long
# as nothing else in the database uses it; this one spells "BELF" in ASCII.
SCHEMA_LOCK_KEY = 0x42454C46


# A new connection costs a TCP handshake and SCRAM password authentication on
# both sides; in the week 14 stepped test that happened for every query. The
# pool keeps connections open between requests instead.
POOL_MIN_SIZE = 2
# Waits have limits, and an HTTP request starts no database work after
# REQUEST_BUDGET_S, so a missing database or a slow query answers 503 within
# about 8 s (5 s budget + a last call of at most 3 s) instead of holding requests
# until the proxy gives up (nginx reads for 10 s). A slow network to a living
# database is not covered and can outlast nginx (docs/design.md).
#
# Seconds a request waits for a free pooled connection before it fails. In the
# staging switchover of 10 December requests hung for about 8 s at 10 s.
POOL_TIMEOUT_S = 2.0
# Seconds libpq waits when the pool opens a new connection.
CONNECT_TIMEOUT_S = 3
# Server-side limits for every pooled connection: a query running longer than
# STATEMENT_TIMEOUT is cancelled, and one waiting longer than LOCK_TIMEOUT for a
# row or table lock fails. Both end in a psycopg.OperationalError, so in a 503.
STATEMENT_TIMEOUT = "2s"
LOCK_TIMEOUT = "1s"
SERVER_OPTIONS = (
    f"-c statement_timeout={STATEMENT_TIMEOUT} -c lock_timeout={LOCK_TIMEOUT}"
)
# Client-side limits for a server that vanished without closing the connection
# (its node went down): the server-side timeouts above never fire then, and the
# kernel would retransmit for minutes. TCP_USER_TIMEOUT_MS fails a connection
# whose sent data stays unacknowledged that long (a query in flight); the
# keepalives find a dead idle connection within about 25 s. Both end in a
# psycopg.OperationalError, which reads retry. Windows ignores tcp_user_timeout.
TCP_USER_TIMEOUT_MS = 3000
KEEPALIVES = {
    "keepalives": 1,
    "keepalives_idle": 10,
    "keepalives_interval": 5,
    "keepalives_count": 3,
}
# Seconds an HTTP request may spend starting database work: after it, pool waits
# are cut short and no retry or new call starts (`request_deadline()`).
REQUEST_BUDGET_S = 5.0
# Seconds an idle connection above the minimum stays open.
POOL_MAX_IDLE_S = 300.0
# Seconds the pool keeps retrying one lost connection. It doubles the pause after
# each failed try, by default for 5 minutes, so after a long outage it could sit
# out a pause of a minute or more while the database was already back. After this
# limit it gives the connection up, and the next borrower (a request or the
# readiness check, every 5 s) starts a new try at once.
POOL_RECONNECT_TIMEOUT_S = 5.0

_pool: ConnectionPool | None = None
_pool_lock = Lock()
# Connections borrowed through `get_connection()` right now. The pool's own
# statistics count the ones it is still trying to open as well.
_borrowed = 0
_borrowed_lock = Lock()
# The current HTTP request's deadline (time.monotonic()), or None outside one
# (startup, the live feed). FastAPI copies the context into the worker thread
# that runs a sync endpoint, so the repositories see the request's value.
_deadline: ContextVar[float | None] = ContextVar("belief_db_deadline", default=None)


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
                reconnect_timeout=POOL_RECONNECT_TIMEOUT_S,
                kwargs={
                    "connect_timeout": CONNECT_TIMEOUT_S,
                    "options": SERVER_OPTIONS,
                    "tcp_user_timeout": TCP_USER_TIMEOUT_MS,
                    **KEEPALIVES,
                },
                check=ConnectionPool.check_connection,
                name="belief",
                open=False,
            )
            _pool.open(wait=False)
        return _pool


def pool_stats() -> dict[str, int]:
    """Return the pool's current statistics, for the metrics.

    Does not open the pool and never waits on the database: `get_stats()` only
    reads counters in memory. It does not take `_pool_lock` either, which
    `get_pool()` holds while creating the pool, so a scrape never queues behind
    that; reading the `_pool` reference is atomic. Counters (`requests_errors`,
    `connections_errors`, `connections_lost`) run from when this pool opened and
    restart at 0 with a new one; psycopg_pool leaves a counter out until it is
    first counted.

    Returns:
        dict[str, int]: psycopg_pool's `get_stats()`, or `{}` before the pool exists.
    """
    pool = _pool
    return pool.get_stats() if pool is not None else {}


def connections_in_use() -> int:
    """Return how many pooled connections are borrowed right now.

    Tells an exhausted pool (the requests hold the connections) from a broken
    one (there is no working connection to lend): both end in `PoolTimeout`.

    Returns:
        int: Connections handed out by `get_connection()` and not yet returned.
    """
    return _borrowed


def _count_borrowed(change: int) -> None:
    """Add `change` to the number of borrowed connections."""
    global _borrowed
    with _borrowed_lock:
        _borrowed += change


def close_pool() -> None:
    """Close the pool and its connections; the next `get_pool()` opens a new one."""
    global _pool
    with _pool_lock:
        pool, _pool = _pool, None
    if pool is not None:
        pool.close()


@contextmanager
def request_deadline(seconds: float = REQUEST_BUDGET_S) -> Iterator[None]:
    """Give the database work inside this block one shared time budget.

    The HTTP middleware wraps every request in it. One request may read the
    session and then the posts, each with retries; without a shared deadline
    each read had its own 5 s, and together they could outlast nginx's 10 s.

    Args:
        seconds: The budget, from now.

    Yields:
        None: Inside the block `get_connection()` and `retry_read` keep to it.
    """
    token = _deadline.set(time.monotonic() + seconds)
    try:
        yield
    finally:
        _deadline.reset(token)


def _seconds_left() -> float | None:
    """Seconds until the current request's deadline, or None outside a request."""
    deadline = _deadline.get()
    return None if deadline is None else deadline - time.monotonic()


@contextmanager
def get_connection(timeout: float | None = None) -> Iterator[Connection]:
    """Borrow a connection from the pool, and give it back on exit.

    Works like the earlier connection per call: whatever the caller did not
    commit is rolled back, so a connection always goes back to the pool idle.

    Args:
        timeout: Seconds to wait for a free connection; None uses
            `POOL_TIMEOUT_S`. Inside `request_deadline()` the wait also ends
            at the deadline. The wait ends in `PoolTimeout`, a
            `psycopg.OperationalError`.

    Yields:
        Connection: A pooled psycopg connection, outside any transaction.

    Raises:
        PoolTimeout: The request's deadline has already passed.
    """
    wait = POOL_TIMEOUT_S if timeout is None else timeout
    left = _seconds_left()
    if left is not None:
        if left <= 0:
            raise PoolTimeout("request deadline passed before the database call")
        wait = min(wait, left)
    pool = get_pool()
    connection = pool.getconn(wait)
    _count_borrowed(1)
    try:
        yield connection
    finally:
        _count_borrowed(-1)
        try:
            if connection.info.transaction_status != TransactionStatus.IDLE:
                connection.rollback()
        except psycopg.Error:
            pass  # A broken connection: the pool discards it.
        pool.putconn(connection)


@contextmanager
def open_connection(connect_timeout: int) -> Iterator[Connection]:
    """Open a connection of its own, outside the pool, and close it on exit.

    For the readiness check when the requests hold every pooled connection: a
    probe that only waited behind them would make an overloaded pod NotReady
    and push its load onto the others. A probe every few seconds makes the
    cost of a new connection negligible.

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

    Waiting for the advisory lock can take longer than the pooled connections'
    2 s `statement_timeout` while another pod creates the schema, so the
    transaction first raises it to 30 s.

    Once this pod holds it, the rest of the transaction gets a `lock_timeout`:
    a `CREATE INDEX` or `ALTER TABLE` waiting on a table lock would otherwise
    queue every request of the pods still serving behind it. A timeout fails
    this pod's start instead; it restarts and tries again, while the old pods
    keep serving.

    Args:
        cursor: A cursor of the connection whose transaction creates the schema.
    """
    cursor.execute("SET LOCAL statement_timeout = '30s'")
    cursor.execute("SELECT pg_advisory_xact_lock(%s)", (SCHEMA_LOCK_KEY,))
    cursor.execute("SET LOCAL lock_timeout = '5s'")


# Bounded retries for reads: at most READ_ATTEMPTS tries, a full-jitter pause of
# up to RETRY_BASE_S * 2**n before try n+1, and no new try after the request's
# deadline, or RETRY_BUDGET_S after the first try outside a request.
READ_ATTEMPTS = 3
RETRY_BASE_S = 0.1
RETRY_BUDGET_S = 5.0


def is_retryable(error: BaseException) -> bool:
    """Whether a failed read may simply be tried again.

    Yes for a lost or refused connection, which a failover causes and a new
    connection fixes. No for a pool timeout (every connection busy: retrying
    adds load) and for a cancelled statement (the query itself is slow: it
    would be slow again).

    Args:
        error: The exception the read raised.

    Returns:
        bool: True when another try can succeed.
    """
    return isinstance(error, psycopg.OperationalError) and not isinstance(
        error, (PoolTimeout, errors.QueryCanceled, errors.LockNotAvailable)
    )


def retry_read[**P, R](read: Callable[P, R]) -> Callable[P, R]:
    """Retry a read-only repository method on connection failures.

    Only for methods that change nothing: a retried write could apply twice.

    Args:
        read: The method to wrap.

    Returns:
        Callable: The same method, retried as described above.
    """

    @functools.wraps(read)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        deadline = _deadline.get() or time.monotonic() + RETRY_BUDGET_S
        for attempt in range(READ_ATTEMPTS):
            try:
                return read(*args, **kwargs)
            except psycopg.Error as error:
                pause = random.uniform(0, RETRY_BASE_S * 2**attempt)  # noqa: S311 -- jitter, not security
                last = attempt + 1 == READ_ATTEMPTS
                over_budget = time.monotonic() + pause >= deadline
                if last or over_budget or not is_retryable(error):
                    raise
                time.sleep(pause)
        raise AssertionError("unreachable")  # pragma: no cover

    return wrapper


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

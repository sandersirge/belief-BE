"""Unit tests for the shared connection pool and `get_connection()` helper.

AI assistance: the `lock_timeout` test updated by Sander Sirge with GitHub
Copilot (Claude Opus 5.5, Dec 2026); the pool and retry tests written by
Sander Sirge with Claude Code (Claude Opus 5.5, Dec 2026). See README.md#ai-usage.
"""

from collections.abc import Iterator
from unittest.mock import MagicMock, call

import psycopg
import pytest
from psycopg import errors
from psycopg.pq import TransactionStatus
from psycopg_pool import ConnectionPool, PoolTimeout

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
        timeout=2.0,
        max_idle=connection_module.POOL_MAX_IDLE_S,
        reconnect_timeout=5.0,
        kwargs={
            "connect_timeout": 3,
            "options": "-c statement_timeout=2s -c lock_timeout=1s",
            "tcp_user_timeout": 3000,
            "keepalives": 1,
            "keepalives_idle": 10,
            "keepalives_interval": 5,
            "keepalives_count": 3,
        },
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

    pool_class.return_value.getconn.assert_called_once_with(2.0)
    connection.rollback.assert_called_once()
    pool_class.return_value.putconn.assert_called_once_with(connection)


def test_connections_in_use_counts_borrowed_connections_also_after_an_error(
    pool_class: MagicMock,
):
    borrowed(pool_class, TransactionStatus.IDLE)

    seen: list[int] = []

    def fail_while_borrowing() -> None:
        with connection_module.get_connection():
            seen.append(connection_module.connections_in_use())
            raise psycopg.OperationalError("lost")

    with pytest.raises(psycopg.OperationalError, match="lost"):
        fail_while_borrowing()
    assert seen == [1]
    assert connection_module.connections_in_use() == 0

    pool_class.return_value.getconn.side_effect = PoolTimeout("no connection")
    with pytest.raises(PoolTimeout), connection_module.get_connection():
        pass
    assert connection_module.connections_in_use() == 0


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


def test_lock_schema_allows_a_long_lock_wait_then_limits_lock_waits():
    cursor = MagicMock()

    connection_module.lock_schema(cursor)

    assert cursor.execute.call_args_list == [
        call("SET LOCAL statement_timeout = '30s'"),
        call("SELECT pg_advisory_xact_lock(%s)", (connection_module.SCHEMA_LOCK_KEY,)),
        call("SET LOCAL lock_timeout = '5s'"),
    ]


@pytest.fixture
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record the retry pauses instead of sleeping, with the largest jitter."""
    pauses: list[float] = []
    monkeypatch.setattr(connection_module.time, "sleep", pauses.append)
    monkeypatch.setattr(connection_module.random, "uniform", lambda _low, high: high)
    return pauses


def failing_then(*outcomes: object) -> MagicMock:
    """A read that raises or returns each outcome in turn."""
    return MagicMock(__name__="read", side_effect=list(outcomes))


def test_retry_read_retries_a_lost_connection_with_growing_pauses(sleeps: list[float]):
    read = failing_then(
        psycopg.OperationalError("server closed the connection"),
        psycopg.OperationalError("connection refused"),
        "rows",
    )

    assert connection_module.retry_read(read)("post", 1) == "rows"

    assert read.call_count == 3
    read.assert_called_with("post", 1)
    assert sleeps == [0.1, 0.2]


def test_retry_read_gives_up_after_three_tries(sleeps: list[float]):
    read = failing_then(*[psycopg.OperationalError("down")] * 3)

    with pytest.raises(psycopg.OperationalError, match="down"):
        connection_module.retry_read(read)()

    assert read.call_count == 3
    assert sleeps == [0.1, 0.2]


@pytest.mark.parametrize(
    "error",
    [
        PoolTimeout("every connection busy"),
        errors.QueryCanceled("canceling statement due to statement timeout"),
        errors.LockNotAvailable("canceling statement due to lock timeout"),
        psycopg.ProgrammingError("syntax error"),
    ],
)
def test_retry_read_does_not_retry_overload_slowness_or_bugs(
    sleeps: list[float], error: psycopg.Error
):
    read = failing_then(error)

    with pytest.raises(type(error)):
        connection_module.retry_read(read)()

    assert read.call_count == 1
    assert sleeps == []


def test_retry_read_stops_when_the_time_budget_is_spent(
    monkeypatch: pytest.MonkeyPatch, sleeps: list[float]
):
    clock = iter([0.0, 4.95])
    monkeypatch.setattr(connection_module.time, "monotonic", lambda: next(clock))
    read = failing_then(psycopg.OperationalError("down"), "rows")

    with pytest.raises(psycopg.OperationalError):
        connection_module.retry_read(read)()

    assert read.call_count == 1
    assert sleeps == []


def test_repository_reads_are_retried_and_writes_are_not():
    from adapter.db.beliefdb.auth.repository.auth_repository import AuthRepository
    from adapter.db.beliefdb.posts.repository.posts_repository import PostsRepository

    def retried(method: object) -> bool:
        return hasattr(method, "__wrapped__")

    reads = ["list_posts", "count_posts", "get", "get_for_viewer", "can_view_image"]
    writes = ["create_post", "upvote", "downvote", "set_privacy", "ensure_schema"]
    assert all(retried(getattr(PostsRepository, name)) for name in reads)
    assert not any(retried(getattr(PostsRepository, name)) for name in writes)
    auth_reads = ["get_user_by_username", "get_user_by_id", "get_user_for_session"]
    auth_writes = ["create_user", "create_session", "revoke_session", "update_password"]
    assert all(retried(getattr(AuthRepository, name)) for name in auth_reads)
    assert not any(retried(getattr(AuthRepository, name)) for name in auth_writes)


def test_request_deadline_shortens_the_pool_wait(
    monkeypatch: pytest.MonkeyPatch, pool_class: MagicMock
):
    borrowed(pool_class, TransactionStatus.IDLE)
    clock = iter([100.0, 104.5])  # deadline set at 100 (+5 s); borrowed at 104.5
    monkeypatch.setattr(connection_module.time, "monotonic", lambda: next(clock))

    with connection_module.request_deadline(), connection_module.get_connection():
        pass

    pool_class.return_value.getconn.assert_called_once_with(pytest.approx(0.5))


def test_no_database_call_starts_after_the_request_deadline(
    monkeypatch: pytest.MonkeyPatch, pool_class: MagicMock
):
    clock = iter([100.0, 105.0])
    monkeypatch.setattr(connection_module.time, "monotonic", lambda: next(clock))

    def call_after_deadline() -> None:
        with connection_module.request_deadline(), connection_module.get_connection():
            pass  # pragma: no cover -- never reached

    with pytest.raises(PoolTimeout, match="deadline"):
        call_after_deadline()
    pool_class.return_value.getconn.assert_not_called()


def test_retry_read_keeps_to_the_request_deadline(
    monkeypatch: pytest.MonkeyPatch, sleeps: list[float]
):
    # Deadline 100 + 1 s; the first try fails at 100.95, so a 0.1 s pause would
    # end past it: no second try, although the 5 s read budget is not spent.
    clock = iter([100.0, 100.95])
    monkeypatch.setattr(connection_module.time, "monotonic", lambda: next(clock))
    read = failing_then(psycopg.OperationalError("down"), "rows")

    with (
        pytest.raises(psycopg.OperationalError),
        connection_module.request_deadline(1.0),
    ):
        connection_module.retry_read(read)()

    assert read.call_count == 1
    assert sleeps == []


def test_the_request_deadline_reaches_sync_endpoints_and_ends_with_the_request():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from application.belief_application import limit_database_time

    app = FastAPI()
    app.middleware("http")(limit_database_time)

    @app.get("/left")
    def left() -> dict[str, float | None]:
        return {"left": connection_module._seconds_left()}

    seconds = TestClient(app).get("/left").json()["left"]

    assert 4 < seconds <= connection_module.REQUEST_BUDGET_S
    assert connection_module._seconds_left() is None


def test_pool_stats_are_empty_before_the_pool_exists_and_do_not_open_it(
    pool_class: MagicMock,
):
    assert connection_module.pool_stats() == {}
    pool_class.assert_not_called()


def test_pool_stats_come_from_the_open_pool(
    monkeypatch: pytest.MonkeyPatch, pool_class: MagicMock
):
    monkeypatch.setenv("DATABASE_URL", "postgresql://db")
    pool_class.return_value.get_stats.return_value = {"pool_size": 3}
    connection_module.get_pool()

    assert connection_module.pool_stats() == {"pool_size": 3}

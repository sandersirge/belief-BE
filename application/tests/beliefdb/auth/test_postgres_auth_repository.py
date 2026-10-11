"""Real-Postgres typed auth mapping; opt-in to an isolated *_test database."""

# ruff: noqa: S105 -- deliberately non-secret placeholder hashes in database tests

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
import pytest

from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity
from adapter.db.beliefdb.auth.entity.session_entity import SessionEntity
from adapter.db.beliefdb.auth.entity.user_entity import UserEntity
from adapter.db.beliefdb.auth.repository.postgres_auth_repository import (
    PostgresAuthRepository,
)
from adapter.db.beliefdb.connection import get_connection


@pytest.fixture
def auth_storage() -> Iterator[tuple[PostgresAuthRepository, str]]:
    try:
        with get_connection() as connection:
            if not connection.info.dbname.endswith("_test"):
                pytest.skip("Auth database tests require an isolated *_test database")
    except psycopg.OperationalError:
        pytest.skip("No reachable PostgreSQL test database")
    repository = PostgresAuthRepository()
    repository.ensure_schema()
    username = f"auth_{uuid4().hex}"
    try:
        yield repository, username
    finally:
        with get_connection() as connection, connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM users WHERE username IN (%s, %s)",
                (username, f"{username}_other"),
            )
            connection.commit()


def test_postgres_maps_typed_credentials_accounts_and_sessions(
    auth_storage: tuple[PostgresAuthRepository, str],
) -> None:
    repository, username = auth_storage
    user = repository.create_user(username, "test-hash")
    assert isinstance(user, UserEntity)
    assert user.username == username
    assert user.password_hash == "test-hash"
    assert repository.create_user(username.upper(), "test-hash") is None
    assert repository.get_user_by_username(username.upper()) == user
    assert repository.get_user_by_id(user.id) == AccountEntity(user.id, username)
    assert repository.get_user_by_username("missing_" + username) is None
    assert repository.get_user_by_id(-1) is None
    assert repository.get_user_for_session("missing_" + username) is None
    session = repository.create_session("digest_" + username, user.id)
    assert isinstance(session, SessionEntity)
    assert session.token_hash == "digest_" + username
    assert session.user_id == user.id
    # PostgreSQL's existing calendar-day interval can cross a daylight-saving change.
    assert (
        timedelta(days=13) < session.expires_at - datetime.now(UTC) < timedelta(days=15)
    )
    assert repository.get_user_for_session(session.token_hash) == user.account()
    repository.revoke_session(session.token_hash)
    repository.revoke_session(session.token_hash)
    assert repository.get_user_for_session(session.token_hash) is None


def test_postgres_password_replacement_and_expiry_preserve_session_semantics(
    auth_storage: tuple[PostgresAuthRepository, str],
) -> None:
    repository, username = auth_storage
    user = repository.create_user(username, "test-hash")
    other = repository.create_user(f"{username}_other", "test-hash")
    assert user is not None
    assert other is not None
    current = repository.create_session("current_" + username, user.id)
    older = repository.create_session("older_" + username, user.id)
    unrelated = repository.create_session("unrelated_" + username, other.id)
    repository.update_password(user.id, "replacement-hash", current.token_hash)
    updated = repository.get_user_by_username(username)
    assert updated is not None
    assert updated.password_hash == "replacement-hash"
    assert repository.get_user_for_session(current.token_hash) == user.account()
    assert repository.get_user_for_session(older.token_hash) is None
    assert repository.get_user_for_session(unrelated.token_hash) == other.account()
    with get_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            "UPDATE user_sessions SET expires_at = now() - interval '1 second' "
            "WHERE token_hash = %s",
            (current.token_hash,),
        )
        connection.commit()
    assert repository.get_user_for_session(current.token_hash) is None

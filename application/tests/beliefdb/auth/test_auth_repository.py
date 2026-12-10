"""SQL-level tests for `AuthRepository` against a mocked connection."""

# ruff: noqa: S106 -- deliberately non-secret placeholder hashes

from datetime import UTC, datetime

import pytest

from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity
from adapter.db.beliefdb.auth.entity.session_entity import SessionEntity
from adapter.db.beliefdb.auth.entity.user_entity import UserEntity
from adapter.db.beliefdb.auth.repository.auth_repository import AuthRepository
from adapter.db.beliefdb.connection import SCHEMA_LOCK_KEY
from testsupport.database import FakeDb

ADA = UserEntity(id=1, username="Ada", password_hash="test-hash")


def test_ensure_schema_creates_users_sessions_and_indexes(db: FakeDb):
    AuthRepository().ensure_schema()

    assert db.statements()[:2] == [
        "SET LOCAL statement_timeout = '30s'",
        "SELECT pg_advisory_xact_lock(%s)",
    ]
    assert db.params()[1] == (SCHEMA_LOCK_KEY,)
    statements = " ".join(db.statements())
    assert "CREATE TABLE IF NOT EXISTS users" in statements
    assert "ON users (lower(username))" in statements
    assert "CREATE TABLE IF NOT EXISTS user_sessions" in statements
    assert "user_sessions_expiry_idx" in statements
    db.connection.commit.assert_called_once()


@pytest.mark.parametrize("created", [ADA, None])
def test_create_user_ignores_username_conflicts(db: FakeDb, created: UserEntity | None):
    db.cursor.fetchone.return_value = created

    assert AuthRepository().create_user("Ada", "test-hash") is created
    assert "ON CONFLICT DO NOTHING" in db.statements()[0]
    assert db.params() == [("Ada", "test-hash")]
    db.connection.commit.assert_called_once()


def test_user_lookups_are_case_insensitive_by_username_and_exact_by_id(db: FakeDb):
    repository = AuthRepository()
    db.cursor.fetchone.return_value = ADA
    assert repository.get_user_by_username("ADA") == ADA

    db.cursor.fetchone.return_value = AccountEntity(1, "Ada")
    assert repository.get_user_by_id(1) == AccountEntity(1, "Ada")

    statements = db.statements()
    assert "WHERE lower(username) = lower(%s)" in statements[0]
    assert "WHERE id = %s" in statements[1]
    assert db.params() == [("ADA",), (1,)]


def test_create_session_stores_a_fourteen_day_digest(db: FakeDb):
    session = SessionEntity("digest", 1, datetime.now(UTC))
    db.cursor.fetchone.return_value = session

    assert AuthRepository().create_session("digest", 1) is session
    assert "now() + interval '14 days'" in db.statements()[0]
    assert db.params() == [("digest", 1)]
    db.connection.commit.assert_called_once()


def test_create_session_fails_loudly_when_no_row_is_returned(db: FakeDb):
    with pytest.raises(RuntimeError, match="returned no row"):
        AuthRepository().create_session("digest", 1)
    db.connection.commit.assert_not_called()


def test_session_lookup_only_accepts_unexpired_sessions(db: FakeDb):
    db.cursor.fetchone.return_value = AccountEntity(1, "Ada")

    assert AuthRepository().get_user_for_session("digest") == AccountEntity(1, "Ada")
    assert "user_sessions.expires_at > now()" in db.statements()[0]
    assert db.params() == [("digest",)]


def test_revoke_session_deletes_the_digest(db: FakeDb):
    AuthRepository().revoke_session("digest")

    assert db.statements() == ["DELETE FROM user_sessions WHERE token_hash = %s"]
    assert db.params() == [("digest",)]
    db.connection.commit.assert_called_once()


def test_password_update_revokes_other_sessions_in_one_transaction(db: FakeDb):
    AuthRepository().update_password(1, "replacement-hash", "current")

    assert db.statements() == [
        "UPDATE users SET password_hash = %s WHERE id = %s",
        "DELETE FROM user_sessions WHERE user_id = %s AND token_hash <> %s",
    ]
    assert db.params() == [("replacement-hash", 1), (1, "current")]
    db.connection.commit.assert_called_once()

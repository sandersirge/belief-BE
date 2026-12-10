"""The `AuthRepository`: PostgreSQL account and server-side session storage.

AI assistance: developed by the team: Sander Sirge's changes made with Claude
(Anthropic) and those by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. The `pg_indexes` check
in `ensure_schema` added by Sander Sirge with GitHub Copilot (Claude Opus 5.5,
Dec 2026). See README.md#ai-usage.
"""

from psycopg.rows import class_row

from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity
from adapter.db.beliefdb.auth.entity.session_entity import SessionEntity
from adapter.db.beliefdb.auth.entity.user_entity import UserEntity
from adapter.db.beliefdb.connection import (
    existing_indexes,
    get_connection,
    lock_schema,
    retry_read,
)

_CREATE_USERS_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""
_CREATE_USERNAME_INDEX_SQL = (
    "CREATE UNIQUE INDEX IF NOT EXISTS users_username_lower_idx "
    "ON users (lower(username))"
)
_CREATE_SESSIONS_SQL = """
CREATE TABLE IF NOT EXISTS user_sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


class AuthRepository:
    """Persists user accounts and hashed opaque session identifiers."""

    def ensure_schema(self) -> None:
        """Create the account/session tables and indexes if absent.

        Holds the schema advisory lock (`lock_schema`) for the transaction, so
        pods starting at the same time create the tables one after another.
        """
        with get_connection() as connection, connection.cursor() as cursor:
            lock_schema(cursor)
            cursor.execute(_CREATE_USERS_SQL)
            cursor.execute(_CREATE_SESSIONS_SQL)
            indexes = existing_indexes(
                cursor, ("users_username_lower_idx", "user_sessions_expiry_idx")
            )
            if "users_username_lower_idx" not in indexes:
                cursor.execute(_CREATE_USERNAME_INDEX_SQL)
            if "user_sessions_expiry_idx" not in indexes:
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS user_sessions_expiry_idx "
                    "ON user_sessions (expires_at)"
                )
            connection.commit()

    def create_user(self, username: str, password_hash: str) -> UserEntity | None:
        """Create an account, returning None when its username is already taken."""
        with (
            get_connection() as connection,
            connection.cursor(row_factory=class_row(UserEntity)) as cursor,
        ):
            cursor.execute(
                """
                INSERT INTO users (username, password_hash)
                VALUES (%s, %s)
                ON CONFLICT DO NOTHING
                RETURNING id, username, password_hash
                """,
                (username, password_hash),
            )
            row = cursor.fetchone()
            connection.commit()
            return row

    @retry_read
    def get_user_by_username(self, username: str) -> UserEntity | None:
        """Find an account by its case-insensitive username."""
        with (
            get_connection() as connection,
            connection.cursor(row_factory=class_row(UserEntity)) as cursor,
        ):
            cursor.execute(
                "SELECT id, username, password_hash FROM users "
                "WHERE lower(username) = lower(%s)",
                (username,),
            )
            return cursor.fetchone()

    @retry_read
    def get_user_by_id(self, user_id: int) -> AccountEntity | None:
        """Find an account by its id."""
        with (
            get_connection() as connection,
            connection.cursor(row_factory=class_row(AccountEntity)) as cursor,
        ):
            cursor.execute("SELECT id, username FROM users WHERE id = %s", (user_id,))
            return cursor.fetchone()

    def create_session(self, token_hash: str, user_id: int) -> SessionEntity:
        """Store a session digest with a fixed 14-day expiration."""
        with (
            get_connection() as connection,
            connection.cursor(row_factory=class_row(SessionEntity)) as cursor,
        ):
            cursor.execute(
                """
                INSERT INTO user_sessions (token_hash, user_id, expires_at)
                VALUES (%s, %s, now() + interval '14 days')
                RETURNING token_hash, user_id, expires_at
                """,
                (token_hash, user_id),
            )
            session = cursor.fetchone()
            if session is None:
                raise RuntimeError("Session insert returned no row")
            connection.commit()
            return session

    @retry_read
    def get_user_for_session(self, token_hash: str) -> AccountEntity | None:
        """Resolve an account from a non-expired session digest."""
        with (
            get_connection() as connection,
            connection.cursor(row_factory=class_row(AccountEntity)) as cursor,
        ):
            cursor.execute(
                """
                SELECT users.id, users.username
                FROM user_sessions
                JOIN users ON users.id = user_sessions.user_id
                WHERE user_sessions.token_hash = %s
                  AND user_sessions.expires_at > now()
                """,
                (token_hash,),
            )
            return cursor.fetchone()

    def revoke_session(self, token_hash: str) -> None:
        """Delete a session digest."""
        with get_connection() as connection, connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM user_sessions WHERE token_hash = %s", (token_hash,)
            )
            connection.commit()

    def update_password(
        self, user_id: int, password_hash: str, current_session_hash: str
    ) -> None:
        """Replace a password hash and revoke other sessions."""
        with get_connection() as connection, connection.cursor() as cursor:
            cursor.execute(
                "UPDATE users SET password_hash = %s WHERE id = %s",
                (password_hash, user_id),
            )
            cursor.execute(
                "DELETE FROM user_sessions WHERE user_id = %s AND token_hash <> %s",
                (user_id, current_session_hash),
            )
            connection.commit()

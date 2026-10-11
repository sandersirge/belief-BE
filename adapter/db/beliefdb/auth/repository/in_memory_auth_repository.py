"""In-memory auth storage used by HTTP tests."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity
from adapter.db.beliefdb.auth.entity.session_entity import SessionEntity
from adapter.db.beliefdb.auth.entity.user_entity import UserEntity


class InMemoryAuthRepository:
    """A lightweight auth repository with the same behavior as PostgreSQL."""

    def __init__(self) -> None:
        self._users: dict[int, UserEntity] = {}
        self._sessions: dict[str, SessionEntity] = {}
        self._next_id = 1

    def create_user(self, username: str, password_hash: str) -> UserEntity | None:
        if any(
            user.username.lower() == username.lower() for user in self._users.values()
        ):
            return None
        user = UserEntity(self._next_id, username, password_hash)
        self._users[self._next_id] = user
        self._next_id += 1
        return user

    def get_user_by_username(self, username: str) -> UserEntity | None:
        return next(
            (
                user
                for user in self._users.values()
                if user.username.lower() == username.lower()
            ),
            None,
        )

    def get_user_by_id(self, user_id: int) -> AccountEntity | None:
        user = self._users.get(user_id)
        return user.account() if user else None

    def create_session(self, token_hash: str, user_id: int) -> SessionEntity:
        session = SessionEntity(
            token_hash=token_hash,
            user_id=user_id,
            expires_at=datetime.now(UTC) + timedelta(days=14),
        )
        self._sessions[token_hash] = session
        return session

    def get_user_for_session(self, token_hash: str) -> AccountEntity | None:
        session = self._sessions.get(token_hash)
        if session is None or session.expires_at <= datetime.now(UTC):
            return None
        return self.get_user_by_id(session.user_id)

    def revoke_session(self, token_hash: str) -> None:
        self._sessions.pop(token_hash, None)

    def update_password(
        self, user_id: int, password_hash: str, current_session_hash: str
    ) -> None:
        if user_id in self._users:
            self._users[user_id] = replace(
                self._users[user_id], password_hash=password_hash
            )
        self._sessions = {
            key: session
            for key, session in self._sessions.items()
            if session.user_id != user_id or key == current_session_hash
        }

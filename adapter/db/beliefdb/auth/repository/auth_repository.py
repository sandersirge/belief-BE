"""Storage contract for accounts and server-side sessions."""

from typing import Protocol

from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity
from adapter.db.beliefdb.auth.entity.session_entity import SessionEntity
from adapter.db.beliefdb.auth.entity.user_entity import UserEntity


class AuthRepository(Protocol):
    """Account and session operations required by authentication endpoints."""

    def create_user(self, username: str, password_hash: str) -> UserEntity | None:
        """Create an account, returning None when its username is already taken."""
        ...

    def get_user_by_username(self, username: str) -> UserEntity | None:
        """Find an account by its normalized username."""
        ...

    def get_user_by_id(self, user_id: int) -> AccountEntity | None:
        """Find an account by its id."""
        ...

    def create_session(self, token_hash: str, user_id: int) -> SessionEntity:
        """Persist a hashed session token for the account."""
        ...

    def get_user_for_session(self, token_hash: str) -> AccountEntity | None:
        """Return the account for a valid, non-expired session token."""
        ...

    def revoke_session(self, token_hash: str) -> None:
        """Revoke the matching session if it exists."""
        ...

    def update_password(
        self, user_id: int, password_hash: str, current_session_hash: str
    ) -> None:
        """Replace the password hash and revoke other sessions."""
        ...

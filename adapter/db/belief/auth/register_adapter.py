"""Narrow storage adapter for account registration.

AI assistance: developed by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

from adapter.db.beliefdb.auth.entity.session_entity import SessionEntity
from adapter.db.beliefdb.auth.entity.user_entity import UserEntity
from adapter.db.beliefdb.auth.repository.auth_repository import AuthRepository


class RegisterAdapter:
    """Create an account and persist its initial session."""

    def __init__(self, repository: AuthRepository) -> None:
        self._repository = repository

    def create_user(self, username: str, password_hash: str) -> UserEntity | None:
        return self._repository.create_user(username, password_hash)

    def create_session(self, token_hash: str, user_id: int) -> SessionEntity:
        return self._repository.create_session(token_hash, user_id)

"""Narrow storage adapter for password replacement.

AI assistance: developed by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

from adapter.db.beliefdb.auth.entity.user_entity import UserEntity
from adapter.db.beliefdb.auth.repository.auth_repository import AuthRepository


class ChangePasswordAdapter:
    """Read credentials and atomically replace the hash/revoke other sessions."""

    def __init__(self, repository: AuthRepository) -> None:
        self._repository = repository

    def get_user_by_username(self, username: str) -> UserEntity | None:
        return self._repository.get_user_by_username(username)

    def update_password(
        self, user_id: int, password_hash: str, current_session_hash: str
    ) -> None:
        self._repository.update_password(user_id, password_hash, current_session_hash)

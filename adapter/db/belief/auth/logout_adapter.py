"""Narrow storage adapter for session revocation."""

from adapter.db.beliefdb.auth.repository.auth_repository import AuthRepository


class LogoutAdapter:
    """Revoke an existing session digest."""

    def __init__(self, repository: AuthRepository) -> None:
        self._repository = repository

    def revoke_session(self, token_hash: str) -> None:
        self._repository.revoke_session(token_hash)

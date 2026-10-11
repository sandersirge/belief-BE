"""Narrow storage adapter for session identity resolution."""

from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity
from adapter.db.beliefdb.auth.repository.auth_repository import AuthRepository


class ResolveSessionAdapter:
    """Read only the non-secret identity of a valid session."""

    def __init__(self, repository: AuthRepository) -> None:
        self._repository = repository

    def get_user_for_session(self, token_hash: str) -> AccountEntity | None:
        return self._repository.get_user_for_session(token_hash)

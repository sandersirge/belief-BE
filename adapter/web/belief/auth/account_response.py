"""Public account response: credentials and session tokens are never serialized."""

from __future__ import annotations

from pydantic import BaseModel

from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity


class AccountResponse(BaseModel):
    """Non-secret account identity returned by authentication endpoints."""

    id: int
    username: str

    @classmethod
    def from_entity(cls, account: AccountEntity) -> AccountResponse:
        return cls(id=account.id, username=account.username)

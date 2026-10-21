"""Public account response: credentials and session tokens are never serialized.

AI assistance: developed by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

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

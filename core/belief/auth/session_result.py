"""Safe account identity and transport-only session result.

AI assistance: developed by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

from dataclasses import dataclass, field

from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity


@dataclass(frozen=True)
class SessionResult:
    """A raw token for cookie transport, never part of the JSON identity."""

    account: AccountEntity
    token: str = field(repr=False)

"""Safe account identity and transport-only session result."""

from dataclasses import dataclass, field

from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity


@dataclass(frozen=True)
class SessionResult:
    """A raw token for cookie transport, never part of the JSON identity."""

    account: AccountEntity
    token: str = field(repr=False)

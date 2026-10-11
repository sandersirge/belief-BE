"""The credential-bearing users table entity."""

from dataclasses import dataclass, field

from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity


@dataclass(frozen=True)
class UserEntity:
    """Internal user row; never serialize this entity as an API response."""

    id: int
    username: str
    password_hash: str = field(repr=False)

    def account(self) -> AccountEntity:
        """Project an identity without carrying its secret hash."""
        return AccountEntity(id=self.id, username=self.username)

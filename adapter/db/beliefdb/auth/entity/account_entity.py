"""Non-secret account projection used outside credential storage."""

from dataclasses import dataclass


@dataclass(frozen=True)
class AccountEntity:
    """Public identity, deliberately excluding password credentials."""

    id: int
    username: str

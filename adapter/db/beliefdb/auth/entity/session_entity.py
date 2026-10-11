"""The stored server-side session entity."""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class SessionEntity:
    """Session digest and expiry; raw browser tokens are never stored."""

    token_hash: str = field(repr=False)
    user_id: int
    expires_at: datetime

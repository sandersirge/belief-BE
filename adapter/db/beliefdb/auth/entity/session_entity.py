"""The stored server-side session entity.

AI assistance: developed by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class SessionEntity:
    """Session digest and expiry; raw browser tokens are never stored."""

    token_hash: str = field(repr=False)
    user_id: int
    expires_at: datetime

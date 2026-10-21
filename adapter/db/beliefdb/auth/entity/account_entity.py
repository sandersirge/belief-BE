"""Non-secret account projection used outside credential storage.

AI assistance: developed by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class AccountEntity:
    """Public identity, deliberately excluding password credentials."""

    id: int
    username: str

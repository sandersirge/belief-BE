"""Cryptographic collaborator port for authentication usecases.

AI assistance: developed by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

from typing import Protocol


class AuthSecurity(Protocol):
    """Password and opaque-token operations, independent of their algorithms."""

    def hash_password(self, password: str) -> str: ...

    def verify_password(self, password_hash: str, password: str) -> bool: ...

    def create_session_token(self) -> str: ...

    def hash_session_token(self, token: str) -> str: ...

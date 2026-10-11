"""Cryptographic collaborator port for authentication usecases."""

from typing import Protocol


class AuthSecurity(Protocol):
    """Password and opaque-token operations, independent of their algorithms."""

    def hash_password(self, password: str) -> str: ...

    def verify_password(self, password_hash: str, password: str) -> bool: ...

    def create_session_token(self) -> str: ...

    def hash_session_token(self, token: str) -> str: ...

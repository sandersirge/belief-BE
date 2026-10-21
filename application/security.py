"""Password hashing and session-token helpers.

AI assistance: developed by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError

_password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash a password with Argon2id and a per-password random salt."""
    return _password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Check a password against an Argon2 hash without leaking mismatch errors."""
    try:
        return _password_hasher.verify(password_hash, password)
    # Keep Python 3.12 syntax; Ruff targets Python 3.14.
    except (VerifyMismatchError, VerificationError):  # fmt: skip
        return False


def create_session_token() -> str:
    """Generate a high-entropy opaque browser session token."""
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    """Return a fixed-length digest for database storage."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

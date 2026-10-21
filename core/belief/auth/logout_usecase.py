"""Idempotent browser-session revocation.

AI assistance: developed by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from adapter.db.belief.auth.logout_adapter import LogoutAdapter
from core.belief.auth.security import AuthSecurity


class LogoutUsecase:
    """Revoke the supplied session, leaving other account sessions intact."""

    @dataclass
    class RequestDto:
        """Optional browser session token."""

        token: str | None = field(repr=False)

    def __init__(self, adapter: LogoutAdapter, security: AuthSecurity) -> None:
        self._adapter = adapter
        self._security = security

    def execute(self, request: LogoutUsecase.RequestDto) -> None:
        """Revoke the browser token if present, ignoring absent/unknown sessions."""
        if request.token:
            self._adapter.revoke_session(
                self._security.hash_session_token(request.token)
            )

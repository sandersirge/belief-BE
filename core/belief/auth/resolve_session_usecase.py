"""Resolve optional browser sessions without exposing credential hashes.

AI assistance: developed by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from adapter.db.belief.auth.resolve_session_adapter import ResolveSessionAdapter
from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity
from core.belief.auth.security import AuthSecurity


class ResolveSessionUsecase:
    """Resolve valid sessions; absent, expired and revoked tokens are anonymous."""

    @dataclass
    class RequestDto:
        """Optional browser token."""

        token: str | None = field(repr=False)

    @dataclass(frozen=True)
    class ResultDto:
        """Resolved identity and digest for later WebSocket revalidation."""

        account: AccountEntity
        session_hash: str = field(repr=False)

    def __init__(self, adapter: ResolveSessionAdapter, security: AuthSecurity) -> None:
        self._adapter = adapter
        self._security = security

    def execute(
        self, request: ResolveSessionUsecase.RequestDto
    ) -> ResolveSessionUsecase.ResultDto | None:
        """Resolve a browser token without exposing its account credentials.

        Returns:
            Non-secret identity and digest, or None for an anonymous visitor.
        """
        if not request.token:
            return None
        session_hash = self._security.hash_session_token(request.token)
        account = self._adapter.get_user_for_session(session_hash)
        if account is None:
            return None
        return self.ResultDto(account=account, session_hash=session_hash)

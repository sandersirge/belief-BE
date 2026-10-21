"""Authenticate credentials and establish a server-side session.

AI assistance: developed by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from adapter.db.belief.auth.login_adapter import LoginAdapter
from core.belief.auth.errors import InvalidCredentialsError
from core.belief.auth.security import AuthSecurity
from core.belief.auth.session_result import SessionResult


class LoginUsecase:
    """Verify credentials before generating or persisting any new session."""

    @dataclass
    class RequestDto:
        """Login credentials."""

        username: str
        password: str = field(repr=False)

    def __init__(self, adapter: LoginAdapter, security: AuthSecurity) -> None:
        self._adapter = adapter
        self._security = security

    def execute(self, request: LoginUsecase.RequestDto) -> SessionResult:
        """Authenticate before creating a new session.

        Returns:
            Non-secret account identity and the raw token for cookie transport.

        Raises:
            InvalidCredentialsError: The supplied credentials cannot authenticate.
        """
        user = self._adapter.get_user_by_username(request.username.strip())
        if user is None or not self._security.verify_password(
            user.password_hash, request.password
        ):
            raise InvalidCredentialsError
        token = self._security.create_session_token()
        self._adapter.create_session(self._security.hash_session_token(token), user.id)
        return SessionResult(account=user.account(), token=token)

"""Register an account and establish its first session.

AI assistance: developed by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from adapter.db.belief.auth.register_adapter import RegisterAdapter
from core.belief.auth.errors import UsernameTakenError
from core.belief.auth.security import AuthSecurity
from core.belief.auth.session_result import SessionResult


class RegisterUsecase:
    """Orchestrate credential hashing, unique account creation and session storage."""

    @dataclass
    class RequestDto:
        """Validated registration credentials."""

        username: str
        password: str = field(repr=False)

    def __init__(self, adapter: RegisterAdapter, security: AuthSecurity) -> None:
        self._adapter = adapter
        self._security = security

    def execute(self, request: RegisterUsecase.RequestDto) -> SessionResult:
        """Create an account and start its first browser session.

        Returns:
            Non-secret account identity and the raw token for cookie transport.

        Raises:
            UsernameTakenError: The normalized username is already registered.
        """
        user = self._adapter.create_user(
            request.username.strip(), self._security.hash_password(request.password)
        )
        if user is None:
            raise UsernameTakenError
        token = self._security.create_session_token()
        self._adapter.create_session(self._security.hash_session_token(token), user.id)
        return SessionResult(account=user.account(), token=token)

"""Replace a password while retaining only the current account session.

AI assistance: developed by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from adapter.db.belief.auth.change_password_adapter import ChangePasswordAdapter
from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity
from core.belief.auth.errors import AuthenticationRequiredError, IncorrectPasswordError
from core.belief.auth.security import AuthSecurity


class ChangePasswordUsecase:
    """Authorize replacement and delegate atomic hash update/session revocation."""

    @dataclass
    class RequestDto:
        """Authenticated identity and validated password replacement."""

        account: AccountEntity
        current_password: str = field(repr=False)
        new_password: str = field(repr=False)
        token: str | None = field(repr=False)

    def __init__(self, adapter: ChangePasswordAdapter, security: AuthSecurity) -> None:
        self._adapter = adapter
        self._security = security

    def execute(self, request: ChangePasswordUsecase.RequestDto) -> None:
        """Replace credentials while keeping only this account's current session.

        Raises:
            IncorrectPasswordError: The current credentials cannot authorize a change.
            AuthenticationRequiredError: No current browser token was supplied.
        """
        user = self._adapter.get_user_by_username(request.account.username)
        if user is None or not self._security.verify_password(
            user.password_hash, request.current_password
        ):
            raise IncorrectPasswordError
        if request.token is None:
            raise AuthenticationRequiredError
        self._adapter.update_password(
            request.account.id,
            self._security.hash_password(request.new_password),
            self._security.hash_session_token(request.token),
        )

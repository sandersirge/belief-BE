"""Framework-free account/session orchestration tests with injected security.

AI assistance: developed by the team: Sander Sirge's changes made with Claude
(Anthropic) and those by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

# ruff: noqa: S105, S106, S107 -- deterministic non-secret test credentials

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest

from adapter.db.belief.auth.change_password_adapter import ChangePasswordAdapter
from adapter.db.belief.auth.login_adapter import LoginAdapter
from adapter.db.belief.auth.logout_adapter import LogoutAdapter
from adapter.db.belief.auth.register_adapter import RegisterAdapter
from adapter.db.belief.auth.resolve_session_adapter import ResolveSessionAdapter
from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity
from adapter.db.beliefdb.auth.entity.session_entity import SessionEntity
from adapter.db.beliefdb.auth.entity.user_entity import UserEntity
from core.belief.auth.change_password_usecase import ChangePasswordUsecase
from core.belief.auth.errors import (
    AuthenticationRequiredError,
    IncorrectPasswordError,
    InvalidCredentialsError,
    UsernameTakenError,
)
from core.belief.auth.login_usecase import LoginUsecase
from core.belief.auth.logout_usecase import LogoutUsecase
from core.belief.auth.register_usecase import RegisterUsecase
from core.belief.auth.resolve_session_usecase import ResolveSessionUsecase


class FakeSecurity:
    """Deterministic collaborator; algorithms are tested in HTTP/security tests."""

    def __init__(self) -> None:
        self.tokens_created = 0

    def hash_password(self, password: str) -> str:
        return f"hashed:{password}"

    def verify_password(self, password_hash: str, password: str) -> bool:
        return password_hash == self.hash_password(password)

    def create_session_token(self) -> str:
        self.tokens_created += 1
        return f"browser-token-{self.tokens_created}"

    def hash_session_token(self, token: str) -> str:
        return f"digest:{token}"


ADA = UserEntity(id=1, username="Ada", password_hash="hashed:initial")


@pytest.fixture
def security() -> FakeSecurity:
    return FakeSecurity()


def _session(token_hash: str, user_id: int = 1) -> SessionEntity:
    return SessionEntity(token_hash, user_id, datetime.now(UTC) + timedelta(days=14))


def test_registration_hashes_credentials_and_stores_only_session_digest(
    auth_repository: MagicMock, security: FakeSecurity
) -> None:
    auth_repository.create_user.return_value = ADA
    auth_repository.create_session.return_value = _session("digest:browser-token-1")

    result = RegisterUsecase(RegisterAdapter(auth_repository), security).execute(
        RegisterUsecase.RequestDto(username=" Ada ", password="initial")
    )

    assert result.account == AccountEntity(id=1, username="Ada")
    assert not hasattr(result.account, "password_hash")
    assert result.token == "browser-token-1"
    assert result.token not in repr(result)
    auth_repository.create_user.assert_called_once_with("Ada", "hashed:initial")
    auth_repository.create_session.assert_called_once_with("digest:browser-token-1", 1)


def test_duplicate_registration_does_not_establish_a_session(
    auth_repository: MagicMock, security: FakeSecurity
) -> None:
    auth_repository.create_user.return_value = None

    with pytest.raises(UsernameTakenError):
        RegisterUsecase(RegisterAdapter(auth_repository), security).execute(
            RegisterUsecase.RequestDto(username="ada", password="other")
        )

    assert security.tokens_created == 0
    auth_repository.create_session.assert_not_called()


@pytest.mark.parametrize(
    ("stored", "password"), [(None, "initial"), (ADA, "incorrect")]
)
def test_failed_login_does_not_create_session(
    auth_repository: MagicMock,
    security: FakeSecurity,
    stored: UserEntity | None,
    password: str,
) -> None:
    auth_repository.get_user_by_username.return_value = stored

    with pytest.raises(InvalidCredentialsError):
        LoginUsecase(LoginAdapter(auth_repository), security).execute(
            LoginUsecase.RequestDto(username="Ada", password=password)
        )

    assert security.tokens_created == 0
    auth_repository.create_session.assert_not_called()


def test_login_trims_username_and_returns_no_credentials(
    auth_repository: MagicMock, security: FakeSecurity
) -> None:
    auth_repository.get_user_by_username.return_value = ADA
    auth_repository.create_session.return_value = _session("digest:browser-token-1")

    result = LoginUsecase(LoginAdapter(auth_repository), security).execute(
        LoginUsecase.RequestDto(username=" ADA ", password="initial")
    )

    assert result.account == AccountEntity(id=1, username="Ada")
    auth_repository.get_user_by_username.assert_called_once_with("ADA")
    auth_repository.create_session.assert_called_once_with("digest:browser-token-1", 1)


def _change_password(
    auth_repository: MagicMock,
    security: FakeSecurity,
    *,
    current_password: str = "initial",
    token: str | None = "current",
) -> None:
    ChangePasswordUsecase(ChangePasswordAdapter(auth_repository), security).execute(
        ChangePasswordUsecase.RequestDto(
            account=AccountEntity(1, "Ada"),
            current_password=current_password,
            new_password="replacement",
            token=token,
        )
    )


def test_password_change_replaces_hash_and_keeps_only_the_current_session(
    auth_repository: MagicMock, security: FakeSecurity
) -> None:
    auth_repository.get_user_by_username.return_value = ADA

    _change_password(auth_repository, security)

    auth_repository.update_password.assert_called_once_with(
        1, "hashed:replacement", "digest:current"
    )


@pytest.mark.parametrize("stored", [ADA, None])
def test_password_change_failure_does_not_mutate_credentials_or_sessions(
    auth_repository: MagicMock, security: FakeSecurity, stored: UserEntity | None
) -> None:
    auth_repository.get_user_by_username.return_value = stored

    with pytest.raises(IncorrectPasswordError):
        _change_password(auth_repository, security, current_password="incorrect")

    auth_repository.update_password.assert_not_called()


def test_password_change_without_session_does_not_replace_hash(
    auth_repository: MagicMock, security: FakeSecurity
) -> None:
    auth_repository.get_user_by_username.return_value = ADA

    with pytest.raises(AuthenticationRequiredError):
        _change_password(auth_repository, security, token=None)

    auth_repository.update_password.assert_not_called()


def test_logout_revokes_only_a_supplied_token(
    auth_repository: MagicMock, security: FakeSecurity
) -> None:
    usecase = LogoutUsecase(LogoutAdapter(auth_repository), security)
    for optional_token in [None, "", "current", "current"]:
        usecase.execute(LogoutUsecase.RequestDto(token=optional_token))

    assert [call.args for call in auth_repository.revoke_session.call_args_list] == [
        ("digest:current",),
        ("digest:current",),
    ]


@pytest.mark.parametrize("token", [None, ""])
def test_resolve_session_treats_absent_tokens_as_visitors_without_lookup(
    auth_repository: MagicMock, security: FakeSecurity, token: str | None
) -> None:
    usecase = ResolveSessionUsecase(ResolveSessionAdapter(auth_repository), security)

    assert usecase.execute(ResolveSessionUsecase.RequestDto(token=token)) is None
    auth_repository.get_user_for_session.assert_not_called()


def test_resolve_session_rejects_tokens_the_repository_does_not_resolve(
    auth_repository: MagicMock, security: FakeSecurity
) -> None:
    auth_repository.get_user_for_session.return_value = None
    usecase = ResolveSessionUsecase(ResolveSessionAdapter(auth_repository), security)

    assert usecase.execute(ResolveSessionUsecase.RequestDto(token="expired")) is None
    auth_repository.get_user_for_session.assert_called_once_with("digest:expired")


def test_resolve_session_returns_identity_and_digest(
    auth_repository: MagicMock, security: FakeSecurity
) -> None:
    auth_repository.get_user_for_session.return_value = AccountEntity(1, "Ada")
    usecase = ResolveSessionUsecase(ResolveSessionAdapter(auth_repository), security)

    result = usecase.execute(ResolveSessionUsecase.RequestDto(token="current"))

    assert result is not None
    assert result.account == AccountEntity(1, "Ada")
    assert result.session_hash == "digest:current"
    assert "digest:current" not in repr(result)


@pytest.mark.parametrize("attribute", ["id", "username", "password_hash"])
def test_user_entities_are_immutable_and_hide_their_hash(attribute: str) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(ADA, attribute, "changed")
    assert "hashed:initial" not in repr(ADA)

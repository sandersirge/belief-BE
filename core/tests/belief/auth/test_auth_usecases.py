"""Framework-free account/session orchestration tests with injected security."""

# ruff: noqa: S106 -- deterministic non-secret test credentials

from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta

import pytest

from adapter.db.belief.auth.change_password_adapter import ChangePasswordAdapter
from adapter.db.belief.auth.login_adapter import LoginAdapter
from adapter.db.belief.auth.logout_adapter import LogoutAdapter
from adapter.db.belief.auth.register_adapter import RegisterAdapter
from adapter.db.belief.auth.resolve_session_adapter import ResolveSessionAdapter
from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity
from adapter.db.beliefdb.auth.entity.user_entity import UserEntity
from adapter.db.beliefdb.auth.repository.in_memory_auth_repository import (
    InMemoryAuthRepository,
)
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


AuthStorage = tuple[InMemoryAuthRepository, FakeSecurity]


@pytest.fixture
def storage() -> AuthStorage:
    return InMemoryAuthRepository(), FakeSecurity()


def test_registration_hashes_credentials_and_stores_only_session_digest(
    storage: AuthStorage,
) -> None:
    repository, security = storage
    result = RegisterUsecase(RegisterAdapter(repository), security).execute(
        RegisterUsecase.RequestDto(username=" Ada ", password="initial")
    )
    assert result.account == AccountEntity(id=1, username="Ada")
    assert not hasattr(result.account, "password_hash")
    user = repository.get_user_by_username("ada")
    assert user == UserEntity(id=1, username="Ada", password_hash="hashed:initial")
    assert "hashed:initial" not in repr(user)
    assert result.token not in repr(result)
    assert repository.get_user_for_session(result.token) is None
    assert (
        repository.get_user_for_session(security.hash_session_token(result.token))
        == result.account
    )
    assert repository.get_user_by_id(999) is None


def test_duplicate_registration_does_not_establish_another_session(
    storage: AuthStorage,
) -> None:
    repository, security = storage
    usecase = RegisterUsecase(RegisterAdapter(repository), security)
    usecase.execute(RegisterUsecase.RequestDto(username="Ada", password="initial"))
    with pytest.raises(UsernameTakenError):
        usecase.execute(RegisterUsecase.RequestDto(username="ada", password="other"))
    assert security.tokens_created == 1


@pytest.mark.parametrize(
    ("username", "password"), [("missing", "initial"), ("Ada", "incorrect")]
)
def test_failed_login_does_not_create_session(
    storage: AuthStorage, username: str, password: str
) -> None:
    repository, security = storage
    repository.create_user("Ada", security.hash_password("initial"))
    with pytest.raises(InvalidCredentialsError):
        LoginUsecase(LoginAdapter(repository), security).execute(
            LoginUsecase.RequestDto(username=username, password=password)
        )
    assert security.tokens_created == 0


def test_login_normalizes_username_and_returns_no_credentials(
    storage: AuthStorage,
) -> None:
    repository, security = storage
    repository.create_user("Ada", security.hash_password("initial"))
    result = LoginUsecase(LoginAdapter(repository), security).execute(
        LoginUsecase.RequestDto(username=" ADA ", password="initial")
    )
    assert result.account == AccountEntity(id=1, username="Ada")
    assert (
        repository.get_user_for_session(security.hash_session_token(result.token))
        == result.account
    )


def test_password_change_preserves_current_session_revokes_only_other_user_sessions(
    storage: AuthStorage,
) -> None:
    repository, security = storage
    repository.create_user("Ada", security.hash_password("initial"))
    repository.create_user("other", security.hash_password("other"))
    for token, user_id in [("current", 1), ("older", 1), ("unrelated", 2)]:
        repository.create_session(security.hash_session_token(token), user_id)
    usecase = ChangePasswordUsecase(ChangePasswordAdapter(repository), security)
    usecase.execute(
        ChangePasswordUsecase.RequestDto(
            account=AccountEntity(1, "Ada"),
            current_password="initial",
            new_password="replacement",
            token="current",
        )
    )
    user = repository.get_user_by_username("Ada")
    assert user is not None
    assert user.password_hash == security.hash_password("replacement")
    assert repository.get_user_for_session(security.hash_session_token("current"))
    assert repository.get_user_for_session(security.hash_session_token("older")) is None
    assert repository.get_user_for_session(security.hash_session_token("unrelated"))


@pytest.mark.parametrize("username", ["Ada", "missing"])
def test_password_change_failure_does_not_mutate_credentials_or_sessions(
    storage: AuthStorage,
    username: str,
) -> None:
    repository, security = storage
    original = repository.create_user("Ada", security.hash_password("initial"))
    repository.create_session(security.hash_session_token("current"), 1)
    with pytest.raises(IncorrectPasswordError):
        ChangePasswordUsecase(ChangePasswordAdapter(repository), security).execute(
            ChangePasswordUsecase.RequestDto(
                account=AccountEntity(1, username),
                current_password="incorrect",
                new_password="replacement",
                token="current",
            )
        )
    assert repository.get_user_by_username("Ada") == original
    assert repository.get_user_for_session(security.hash_session_token("current"))


def test_password_change_without_session_does_not_replace_hash(
    storage: AuthStorage,
) -> None:
    repository, security = storage
    original = repository.create_user("Ada", security.hash_password("initial"))
    with pytest.raises(AuthenticationRequiredError):
        ChangePasswordUsecase(ChangePasswordAdapter(repository), security).execute(
            ChangePasswordUsecase.RequestDto(
                account=AccountEntity(1, "Ada"),
                current_password="initial",
                new_password="replacement",
                token=None,
            )
        )
    assert repository.get_user_by_username("Ada") == original


def test_logout_is_idempotent_and_does_not_revoke_other_sessions(
    storage: AuthStorage,
) -> None:
    repository, security = storage
    repository.create_user("Ada", security.hash_password("initial"))
    for token in ["current", "other"]:
        repository.create_session(security.hash_session_token(token), 1)
    usecase = LogoutUsecase(LogoutAdapter(repository), security)
    for optional_token in [None, "", "missing", "current", "current"]:
        usecase.execute(LogoutUsecase.RequestDto(token=optional_token))
    assert (
        repository.get_user_for_session(security.hash_session_token("current")) is None
    )
    assert repository.get_user_for_session(security.hash_session_token("other"))


def test_resolve_session_rejects_absent_expired_revoked_and_unknown_tokens(
    storage: AuthStorage,
) -> None:
    repository, security = storage
    repository.create_user("Ada", security.hash_password("initial"))
    digest = security.hash_session_token("current")
    session = repository.create_session(digest, 1)
    assert session.user_id == 1
    assert (
        timedelta(days=13) < session.expires_at - datetime.now(UTC) < timedelta(days=14)
    )
    usecase = ResolveSessionUsecase(ResolveSessionAdapter(repository), security)
    for token in [None, "", "missing"]:
        assert usecase.execute(ResolveSessionUsecase.RequestDto(token=token)) is None
    result = usecase.execute(ResolveSessionUsecase.RequestDto(token="current"))
    assert result is not None
    assert result.account == AccountEntity(1, "Ada")
    assert result.session_hash == digest
    repository._sessions[digest] = replace(
        session, expires_at=datetime.now(UTC) - timedelta(seconds=1)
    )
    assert usecase.execute(ResolveSessionUsecase.RequestDto(token="current")) is None
    repository.revoke_session(digest)
    assert usecase.execute(ResolveSessionUsecase.RequestDto(token="current")) is None


@pytest.mark.parametrize("attribute", ["id", "username", "password_hash"])
def test_user_entities_are_immutable_and_update_does_not_mutate_prior_results(
    storage: AuthStorage,
    attribute: str,
) -> None:
    repository, security = storage
    original = repository.create_user("Ada", security.hash_password("initial"))
    assert original is not None
    with pytest.raises(FrozenInstanceError):
        setattr(original, attribute, "changed")
    repository.update_password(1, security.hash_password("replacement"), "unused")
    repository.update_password(999, "unused", "unused")
    assert original.password_hash == security.hash_password("initial")
    assert repository.get_user_by_username("Ada") != original

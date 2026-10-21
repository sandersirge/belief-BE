"""HTTP integration tests for account registration and session handling.

AI assistance: developed by the team: Sander Sirge's changes made with Claude
(Anthropic) and those by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

# ruff: noqa: S107 -- deterministic non-secret test credentials

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity
from adapter.db.beliefdb.auth.entity.session_entity import SessionEntity
from adapter.db.beliefdb.auth.entity.user_entity import UserEntity
from adapter.security.auth_security_adapter import AuthSecurityAdapter
from adapter.web.belief.auth.auth_dependencies import SESSION_COOKIE
from testsupport.http import SignIn
from testsupport.metrics import RecordedMetrics

SECURITY = AuthSecurityAdapter()
ADA = AccountEntity(id=1, username="ada")


def _stored_user(password: str = "CorrectHorse1!") -> UserEntity:
    return UserEntity(
        id=1, username="ada", password_hash=SECURITY.hash_password(password)
    )


def _session(digest: str) -> SessionEntity:
    return SessionEntity(digest, 1, datetime.now(UTC) + timedelta(days=14))


def test_register_creates_account_and_httponly_session(
    client: TestClient, auth_repository: MagicMock
) -> None:
    auth_repository.create_user.side_effect = lambda username, password_hash: (
        UserEntity(id=1, username=username, password_hash=password_hash)
    )
    auth_repository.create_session.side_effect = lambda digest, _: _session(digest)

    response = client.post(
        "/auth/register",
        json={"username": " ada ", "password": "CorrectHorse1!"},
    )

    assert response.status_code == 201
    assert response.json() == {"id": 1, "username": "ada"}
    assert "httponly" in response.headers["set-cookie"].lower()
    username, password_hash = auth_repository.create_user.call_args.args
    assert username == "ada"
    assert password_hash.startswith("$argon2id$")
    token = response.cookies[SESSION_COOKIE]
    auth_repository.create_session.assert_called_once_with(
        SECURITY.hash_session_token(token), 1
    )


def test_register_rejects_weak_passwords_before_touching_storage(
    client: TestClient, auth_repository: MagicMock
) -> None:
    weak = client.post(
        "/auth/register", json={"username": "ada", "password": "password"}
    )

    assert weak.status_code == 422
    auth_repository.create_user.assert_not_called()


def test_register_reports_a_taken_username(
    client: TestClient, auth_repository: MagicMock
) -> None:
    auth_repository.create_user.return_value = None

    duplicate = client.post(
        "/auth/register",
        json={"username": "Ada", "password": "OtherPassword1!"},
    )

    assert duplicate.status_code == 409
    assert "set-cookie" not in duplicate.headers
    auth_repository.create_session.assert_not_called()


@pytest.mark.parametrize(
    "username", ["x", "space name", "!" * 5, "<script>alert(1)</script>"]
)
def test_registration_invalid_username_preserves_validation_response(
    client: TestClient, auth_repository: MagicMock, username: str
) -> None:
    response = client.post(
        "/auth/register", json={"username": username, "password": "CorrectHorse1!"}
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": "Username must be 3-32 letters, numbers, or underscores"
    }
    auth_repository.create_user.assert_not_called()


def test_login_verifies_the_stored_hash_and_sets_a_session_cookie(
    client: TestClient, auth_repository: MagicMock, recorded_metrics: RecordedMetrics
) -> None:
    auth_repository.get_user_by_username.return_value = _stored_user()
    auth_repository.create_session.side_effect = lambda digest, _: _session(digest)

    response = client.post(
        "/auth/login", json={"username": "ADA", "password": "CorrectHorse1!"}
    )

    assert response.status_code == 200
    assert response.json() == {"id": 1, "username": "ada"}
    token = response.cookies[SESSION_COOKIE]
    auth_repository.create_session.assert_called_once_with(
        SECURITY.hash_session_token(token), 1
    )
    assert recorded_metrics.value("belief.logins", result="success") == 1
    assert recorded_metrics.value("belief.logins", result="failure") == 0


@pytest.mark.parametrize("stored", [_stored_user(), None])
def test_failed_login_keeps_the_transport_contract(
    client: TestClient,
    auth_repository: MagicMock,
    recorded_metrics: RecordedMetrics,
    stored: UserEntity | None,
) -> None:
    auth_repository.get_user_by_username.return_value = stored

    invalid = client.post(
        "/auth/login", json={"username": "ada", "password": "WrongPassword1!"}
    )

    assert invalid.status_code == 401
    assert invalid.json() == {"detail": "Invalid username or password"}
    assert "set-cookie" not in invalid.headers
    auth_repository.create_session.assert_not_called()
    assert recorded_metrics.value("belief.logins", result="failure") == 1


def test_current_account_requires_a_resolvable_session(
    client: TestClient, sign_in: SignIn
) -> None:
    assert client.get("/auth/me").status_code == 401

    sign_in(client, ADA)

    assert client.get("/auth/me").json() == {"id": 1, "username": "ada"}


def test_logout_revokes_the_session_and_expires_the_cookie(
    client: TestClient, auth_repository: MagicMock, sign_in: SignIn
) -> None:
    sign_in(client, ADA)
    token = client.cookies[SESSION_COOKIE]

    response = client.post("/auth/logout")

    assert response.status_code == 204
    assert not response.content
    assert "httponly" in response.headers["set-cookie"].lower()
    auth_repository.revoke_session.assert_called_once_with(
        SECURITY.hash_session_token(token)
    )
    assert client.get("/auth/me").status_code == 401


def test_logout_without_session_still_expires_the_cookie(
    client: TestClient, auth_repository: MagicMock
) -> None:
    response = client.post("/auth/logout")

    assert response.status_code == 204
    assert "httponly" in response.headers["set-cookie"].lower()
    auth_repository.revoke_session.assert_not_called()


def test_password_change_requires_the_current_password(
    client: TestClient, auth_repository: MagicMock, sign_in: SignIn
) -> None:
    sign_in(client, ADA)
    auth_repository.get_user_by_username.return_value = _stored_user()

    invalid = client.post(
        "/auth/password",
        json={"current_password": "WrongPassword1!", "new_password": "NewCorrect2@"},
    )
    weak_replacement = client.post(
        "/auth/password",
        json={"current_password": "CorrectHorse1!", "new_password": "weak"},
    )

    assert invalid.status_code == 401
    assert weak_replacement.status_code == 422
    auth_repository.update_password.assert_not_called()


def test_password_change_keeps_only_the_current_session(
    client: TestClient, auth_repository: MagicMock, sign_in: SignIn
) -> None:
    sign_in(client, ADA)
    token = client.cookies[SESSION_COOKIE]
    auth_repository.get_user_by_username.return_value = _stored_user()

    changed = client.post(
        "/auth/password",
        json={"current_password": "CorrectHorse1!", "new_password": "NewCorrect2@"},
    )

    assert changed.status_code == 204
    user_id, new_hash, kept_session = auth_repository.update_password.call_args.args
    assert user_id == 1
    assert SECURITY.verify_password(new_hash, "NewCorrect2@")
    assert kept_session == SECURITY.hash_session_token(token)
    assert client.get("/auth/me").status_code == 200


def test_production_auth_requests_are_rejected_before_https(
    client: TestClient,
    auth_repository: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "true")

    response = client.post(
        "/auth/login",
        json={"username": "ada", "password": "CorrectHorse1!"},
        headers={"X-Forwarded-Proto": "http"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "HTTPS is required for authentication"
    auth_repository.get_user_by_username.assert_not_called()

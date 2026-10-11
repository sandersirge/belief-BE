"""HTTP integration tests for account registration and session handling."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from adapter.db.beliefdb.auth.repository.in_memory_auth_repository import (
    InMemoryAuthRepository,
)
from application.belief_application import app
from application.composition import get_auth_repository

AuthClient = tuple[TestClient, InMemoryAuthRepository]


@pytest.fixture
def auth_client() -> Iterator[AuthClient]:
    repository = InMemoryAuthRepository()
    app.dependency_overrides[get_auth_repository] = lambda: repository
    client = TestClient(app)
    yield client, repository
    app.dependency_overrides.pop(get_auth_repository, None)


def test_register_creates_account_and_httponly_session(auth_client: AuthClient) -> None:
    client, repository = auth_client
    response = client.post(
        "/auth/register",
        json={"username": "ada", "password": "CorrectHorse1!"},
    )

    assert response.status_code == 201
    assert response.json() == {"id": 1, "username": "ada"}
    assert "password" not in response.json()
    assert response.headers["set-cookie"].lower().find("httponly") >= 0
    assert client.get("/auth/me").json() == response.json()
    stored = repository.get_user_by_username("ada")
    assert stored is not None
    assert stored.password_hash.startswith("$argon2id$")


def test_register_enforces_password_requirements_and_username_uniqueness(
    auth_client: AuthClient,
) -> None:
    client, _ = auth_client
    weak = client.post(
        "/auth/register", json={"username": "ada", "password": "password"}
    )
    assert weak.status_code == 422

    created = client.post(
        "/auth/register",
        json={"username": "ada", "password": "CorrectHorse1!"},
    )
    assert created.status_code == 201
    duplicate = client.post(
        "/auth/register",
        json={"username": "Ada", "password": "OtherPassword1!"},
    )
    assert duplicate.status_code == 409


def test_login_logout_and_current_account(auth_client: AuthClient) -> None:
    client, _ = auth_client
    client.post(
        "/auth/register",
        json={"username": "ada", "password": "CorrectHorse1!"},
    )
    client.post("/auth/logout")
    assert client.get("/auth/me").status_code == 401

    invalid = client.post(
        "/auth/login", json={"username": "ada", "password": "WrongPassword1!"}
    )
    assert invalid.status_code == 401
    logged_in = client.post(
        "/auth/login", json={"username": "ada", "password": "CorrectHorse1!"}
    )
    assert logged_in.status_code == 200
    assert logged_in.json() == {"id": 1, "username": "ada"}
    assert client.post("/auth/logout").status_code == 204
    assert client.get("/auth/me").status_code == 401


def test_password_change_requires_current_password_and_keeps_current_session(
    auth_client: AuthClient,
) -> None:
    client, _ = auth_client
    client.post(
        "/auth/register",
        json={"username": "ada", "password": "CorrectHorse1!"},
    )
    invalid = client.post(
        "/auth/password",
        json={
            "current_password": "WrongPassword1!",
            "new_password": "NewCorrect2@",
        },
    )
    assert invalid.status_code == 401
    weak_replacement = client.post(
        "/auth/password",
        json={"current_password": "CorrectHorse1!", "new_password": "weak"},
    )
    assert weak_replacement.status_code == 422

    changed = client.post(
        "/auth/password",
        json={
            "current_password": "CorrectHorse1!",
            "new_password": "NewCorrect2@",
        },
    )
    assert changed.status_code == 204
    assert client.get("/auth/me").status_code == 200

    client.post("/auth/logout")
    login = client.post(
        "/auth/login",
        json={"username": "ada", "password": "NewCorrect2@"},
    )
    assert login.status_code == 200


def test_production_auth_requests_are_rejected_before_https(
    auth_client: AuthClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = auth_client
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "true")

    response = client.post(
        "/auth/login",
        json={"username": "ada", "password": "CorrectHorse1!"},
        headers={"X-Forwarded-Proto": "http"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "HTTPS is required for authentication"


def test_password_replacement_revokes_other_browser_session(
    auth_client: AuthClient,
) -> None:
    client, _ = auth_client
    client.post(
        "/auth/register",
        json={"username": "ada", "password": "CorrectHorse1!"},
    )
    other = TestClient(app)
    other.post(
        "/auth/login",
        json={"username": "ADA", "password": "CorrectHorse1!"},
    )
    assert other.get("/auth/me").status_code == 200
    changed = client.post(
        "/auth/password",
        json={"current_password": "CorrectHorse1!", "new_password": "NewCorrect2@"},
    )
    assert changed.status_code == 204
    assert client.get("/auth/me").json() == {"id": 1, "username": "ada"}
    assert other.get("/auth/me").status_code == 401
    assert (
        other.post(
            "/auth/login", json={"username": "ada", "password": "CorrectHorse1!"}
        ).status_code
        == 401
    )


def test_logout_without_session_and_unknown_login_keep_transport_contract(
    auth_client: AuthClient,
) -> None:
    client, _ = auth_client
    response = client.post("/auth/logout")
    assert response.status_code == 204
    assert not response.content
    assert "httponly" in response.headers["set-cookie"].lower()
    invalid = client.post(
        "/auth/login", json={"username": "missing", "password": "WrongPassword1!"}
    )
    assert invalid.status_code == 401
    assert invalid.json() == {"detail": "Invalid username or password"}
    assert "set-cookie" not in invalid.headers


@pytest.mark.parametrize("username", ["x", "space name", "!" * 5])
def test_registration_invalid_username_preserves_validation_response(
    auth_client: AuthClient,
    username: str,
) -> None:
    client, repository = auth_client
    response = client.post(
        "/auth/register", json={"username": username, "password": "CorrectHorse1!"}
    )
    assert response.status_code == 422
    assert response.json() == {
        "detail": "Username must be 3-32 letters, numbers, or underscores"
    }
    assert repository.get_user_by_username(username) is None

"""Unit tests for application configuration (no live database required)."""

from application.config import (
    DEFAULT_CORS_ORIGINS,
    DEFAULT_LOCAL_DATABASE_URL,
    DEFAULT_PUBLIC_BASE_URL,
    DEFAULT_UPLOAD_DIR,
    get_cors_origins,
    get_database_url,
    get_public_base_url,
    get_session_cookie_secure,
    get_upload_dir,
)


def test_get_database_url_defaults_to_local_dev_url(monkeypatch) -> None:
    """Without DATABASE_URL set, the local dev default should be used."""
    monkeypatch.delenv("DATABASE_URL", raising=False)

    assert get_database_url() == DEFAULT_LOCAL_DATABASE_URL


def test_get_database_url_uses_environment_override(monkeypatch) -> None:
    """DATABASE_URL, when set, takes precedence over the default."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://example/override")

    assert get_database_url() == "postgresql://example/override"


def test_get_cors_origins_defaults_to_local_frontend(monkeypatch) -> None:
    """Without CORS_ORIGINS set, only the local frontend dev server is allowed."""
    monkeypatch.delenv("CORS_ORIGINS", raising=False)

    assert get_cors_origins() == [DEFAULT_CORS_ORIGINS]


def test_get_cors_origins_parses_comma_separated_override(monkeypatch) -> None:
    """CORS_ORIGINS, when set, is split on commas with whitespace trimmed."""
    monkeypatch.setenv(
        "CORS_ORIGINS", " https://belief-reddit-vm.cloud.ut.ee ,http://localhost:4200"
    )

    assert get_cors_origins() == [
        "https://belief-reddit-vm.cloud.ut.ee",
        "http://localhost:4200",
    ]


def test_get_cors_origins_skips_blank_entries(monkeypatch) -> None:
    """Empty entries (e.g. a trailing comma) are dropped, not kept as ''."""
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:4200,,")

    assert get_cors_origins() == ["http://localhost:4200"]


def test_get_public_base_url_defaults_to_local_backend_origin(monkeypatch) -> None:
    """Without PUBLIC_BASE_URL set, the historical local-dev origin is used."""
    monkeypatch.delenv("PUBLIC_BASE_URL", raising=False)

    assert get_public_base_url() == DEFAULT_PUBLIC_BASE_URL


def test_get_public_base_url_uses_environment_override(monkeypatch) -> None:
    """PUBLIC_BASE_URL, when set (e.g. '' in production), takes precedence."""
    monkeypatch.setenv("PUBLIC_BASE_URL", "")

    assert get_public_base_url() == ""


def test_get_upload_dir_defaults_to_relative_uploads(monkeypatch) -> None:
    """Without UPLOAD_DIR set, the historical relative path is used."""
    monkeypatch.delenv("UPLOAD_DIR", raising=False)

    assert get_upload_dir() == DEFAULT_UPLOAD_DIR


def test_get_upload_dir_uses_environment_override(monkeypatch) -> None:
    """UPLOAD_DIR, when set, takes precedence over the default."""
    monkeypatch.setenv("UPLOAD_DIR", "/var/lib/belief/uploads")

    assert get_upload_dir() == "/var/lib/belief/uploads"


def test_session_cookie_is_not_secure_by_default_for_local_http(monkeypatch) -> None:
    monkeypatch.delenv("SESSION_COOKIE_SECURE", raising=False)

    assert get_session_cookie_secure() is False


def test_session_cookie_secure_can_be_enabled(monkeypatch) -> None:
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "TRUE")

    assert get_session_cookie_secure() is True

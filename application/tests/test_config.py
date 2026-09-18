"""Unit tests for application configuration (no live database required)."""

from application.config import DEFAULT_LOCAL_DATABASE_URL, get_database_url


def test_get_database_url_defaults_to_local_dev_url(monkeypatch) -> None:
    """Without DATABASE_URL set, the local dev default should be used."""
    monkeypatch.delenv("DATABASE_URL", raising=False)

    assert get_database_url() == DEFAULT_LOCAL_DATABASE_URL


def test_get_database_url_uses_environment_override(monkeypatch) -> None:
    """DATABASE_URL, when set, takes precedence over the default."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://example/override")

    assert get_database_url() == "postgresql://example/override"

"""Unit tests for application configuration (no live database required).

AI assistance: developed by the team: Sander Sirge's changes made with Claude
(Anthropic) and those by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

import pytest

from application.config import (
    DEFAULT_APP_VERSION,
    DEFAULT_CORS_ORIGINS,
    DEFAULT_LOCAL_DATABASE_URL,
    DEFAULT_METRICS_HOST,
    DEFAULT_METRICS_PORT,
    DEFAULT_PUBLIC_BASE_URL,
    DEFAULT_UPLOAD_DIR,
    get_app_commit_timestamp,
    get_app_deployed_at,
    get_app_version,
    get_cors_origins,
    get_database_url,
    get_db_pool_max_size,
    get_metrics_host,
    get_metrics_port,
    get_public_base_url,
    get_session_cookie_secure,
    get_tracing_enabled,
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


def test_metrics_endpoint_defaults_to_loopback_port_9464(monkeypatch) -> None:
    """The metrics port is separate from the app and unreachable off-host."""
    monkeypatch.delenv("METRICS_HOST", raising=False)
    monkeypatch.delenv("METRICS_PORT", raising=False)

    assert get_metrics_host() == DEFAULT_METRICS_HOST == "127.0.0.1"
    assert get_metrics_port() == DEFAULT_METRICS_PORT == 9464


def test_metrics_endpoint_uses_environment_overrides(monkeypatch) -> None:
    """METRICS_HOST/METRICS_PORT, when set, take precedence."""
    monkeypatch.setenv("METRICS_HOST", "10.0.0.5")
    monkeypatch.setenv("METRICS_PORT", "9999")

    assert get_metrics_host() == "10.0.0.5"
    assert get_metrics_port() == 9999


def test_build_info_defaults_to_unknown_for_local_dev(monkeypatch) -> None:
    """Without pipeline values the build is unknown and timestamps are 0."""
    for name in ("APP_VERSION", "APP_DEPLOYED_AT", "APP_COMMIT_TIMESTAMP"):
        monkeypatch.delenv(name, raising=False)

    assert get_app_version() == DEFAULT_APP_VERSION == "unknown"
    assert get_app_deployed_at() == 0
    assert get_app_commit_timestamp() == 0


def test_build_info_reads_pipeline_values(monkeypatch) -> None:
    """The deploy writes the short SHA and Unix-second timestamps."""
    monkeypatch.setenv("APP_VERSION", "e6451a4")
    monkeypatch.setenv("APP_DEPLOYED_AT", "1760900000")
    monkeypatch.setenv("APP_COMMIT_TIMESTAMP", "1760890000")

    assert get_app_version() == "e6451a4"
    assert get_app_deployed_at() == 1_760_900_000
    assert get_app_commit_timestamp() == 1_760_890_000


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-12-10T15:00:00+02:00", 1_796_907_600),
        ("2026-12-10T13:00:00Z", 1_796_907_600),
        ("2026-12-10T13:00:00", 1_796_907_600),
    ],
)
def test_commit_timestamp_accepts_gitlabs_iso_8601(monkeypatch, raw, expected) -> None:
    """The deploy passes CI_COMMIT_TIMESTAMP as GitLab gives it; no zone means UTC."""
    monkeypatch.setenv("APP_COMMIT_TIMESTAMP", raw)

    assert get_app_commit_timestamp() == expected


def test_build_info_ignores_blank_or_malformed_values(monkeypatch) -> None:
    """A missing pipeline value must not stop the backend from starting."""
    monkeypatch.setenv("APP_VERSION", "")
    monkeypatch.setenv("APP_DEPLOYED_AT", "not-a-number")
    monkeypatch.setenv("APP_COMMIT_TIMESTAMP", "")

    assert get_app_version() == "unknown"
    assert get_app_deployed_at() == 0
    assert get_app_commit_timestamp() == 0


def test_tracing_is_off_without_an_otlp_endpoint(monkeypatch) -> None:
    monkeypatch.delenv("OTEL_TRACES_EXPORTER", raising=False)
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", raising=False)
    assert get_tracing_enabled() is False

    monkeypatch.setenv("OTEL_TRACES_EXPORTER", "otlp")
    assert get_tracing_enabled() is False


def test_tracing_is_on_with_the_otlp_exporter_and_an_endpoint(monkeypatch) -> None:
    monkeypatch.setenv("OTEL_TRACES_EXPORTER", "otlp")
    monkeypatch.setenv(
        "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "https://example.test/v1/traces"
    )
    assert get_tracing_enabled() is True

    monkeypatch.setenv("OTEL_TRACES_EXPORTER", "none")
    assert get_tracing_enabled() is False


def test_db_pool_max_size_defaults_to_10(monkeypatch) -> None:
    monkeypatch.delenv("DB_POOL_MAX_SIZE", raising=False)

    assert get_db_pool_max_size() == 10


def test_db_pool_max_size_uses_environment_override(monkeypatch) -> None:
    monkeypatch.setenv("DB_POOL_MAX_SIZE", "4")

    assert get_db_pool_max_size() == 4

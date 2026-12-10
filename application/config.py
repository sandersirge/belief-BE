"""Application configuration read from environment variables.

Kept deliberately small: every setting has a default matching local
development (see `docs/dev.md`), so the app runs out of the box from a
fresh clone. Production deployments (see `docs/dev.md#containers-and-kubernetes`)
override these through the `belief-be-config` ConfigMap (`k8s/`).

AI assistance: first version and the production settings generated with Claude
(Anthropic); Ralf Andreas Vendel's changes were made with GitHub Copilot (auto
mode, GPT-6) assisting; the APP_* build-info readers were written with Claude
Code (Oct 2026), their ISO 8601 parsing by Sander Sirge with Claude Code (Dec
2026). All reviewed, run and tested by the team; see
README.md#ai-usage.
"""

import os
from datetime import UTC, datetime

DEFAULT_LOCAL_DATABASE_URL = "postgresql://belief:belief@localhost:5432/belief"
DEFAULT_CORS_ORIGINS = "http://localhost:4200"
DEFAULT_PUBLIC_BASE_URL = "http://127.0.0.1:8000"
DEFAULT_UPLOAD_DIR = "uploads"
# Loopback by default, so a local run never exposes metrics to other hosts; the
# Kubernetes ConfigMap sets METRICS_HOST=0.0.0.0 so VictoriaMetrics can scrape the pod.
DEFAULT_METRICS_HOST = "127.0.0.1"
DEFAULT_METRICS_PORT = 9464
# Connections one backend process may hold. With 6 pods (the maximum of 5 replicas
# plus one during a rollout) that is 60 of PostgreSQL's 100, plus one listener each.
DEFAULT_DB_POOL_MAX_SIZE = 10
DEFAULT_APP_VERSION = "unknown"


def get_database_url() -> str:
    """Return the database connection string to use.

    Reads the `DATABASE_URL` environment variable if set; otherwise falls
    back to the default local development database (see
    `docs/dev.md#set-up-the-local-database-postgresql`).

    Returns:
        str: A PostgreSQL connection string for psycopg and its pool.
    """
    return os.environ.get("DATABASE_URL", DEFAULT_LOCAL_DATABASE_URL)


def get_db_pool_max_size() -> int:
    """Return how many database connections one backend process may hold.

    Reads `DB_POOL_MAX_SIZE`; defaults to 10. Every pod has a pool of its own,
    so this times the number of pods must stay under PostgreSQL's
    `max_connections` (100), with room for the listeners and the operator.
    """
    return int(os.environ.get("DB_POOL_MAX_SIZE", str(DEFAULT_DB_POOL_MAX_SIZE)))


def get_cors_origins() -> list[str]:
    """Return the list of origins allowed by `CORSMiddleware`.

    Reads a comma-separated `CORS_ORIGINS` environment variable if set
    (e.g. `https://belief.kubernetes.devops.cs.ut.ee`); otherwise falls back to
    the frontend's local dev server origin.

    Returns:
        list[str]: Allowed CORS origins, in the order given.
    """
    raw = os.environ.get("CORS_ORIGINS", DEFAULT_CORS_ORIGINS)
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def get_public_base_url() -> str:
    """Return the base URL prefixed onto `image_url` values in responses.

    Reads `PUBLIC_BASE_URL` if set. Defaults to the local dev backend's own
    origin, matching historical behavior. Production sets this to an empty
    string, since Nginx serves the frontend and proxies `/uploads/` from the
    same origin there, so a relative path (e.g. `/uploads/posts/x.png`) is
    enough -- see `docs/dev.md#containers-and-kubernetes`.

    Returns:
        str: A URL prefix (possibly empty) to join with an `/uploads/...`
        path.
    """
    return os.environ.get("PUBLIC_BASE_URL", DEFAULT_PUBLIC_BASE_URL)


def get_upload_dir() -> str:
    """Return the directory used to store and serve uploaded post images.

    Reads `UPLOAD_DIR` if set; otherwise falls back to a relative `uploads`
    directory under the process's working directory (matching historical
    local-dev behavior). The container image sets this to
    `/var/lib/belief/uploads`, where Kubernetes mounts the Longhorn volume
    `belief-be-uploads-shared` -- see `docs/dev.md#containers-and-kubernetes`.

    Returns:
        str: Filesystem path to the uploads root directory.
    """
    return os.environ.get("UPLOAD_DIR", DEFAULT_UPLOAD_DIR)


def get_session_cookie_secure() -> bool:
    """Return whether the session cookie must use the Secure attribute."""
    return os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"


def get_metrics_host() -> str:
    """Return the interface the Prometheus `/metrics` endpoint binds to.

    Reads `METRICS_HOST`; defaults to loopback so the metrics port is never
    exposed to the internet (see `docs/design.md#metrics`).
    """
    return os.environ.get("METRICS_HOST", DEFAULT_METRICS_HOST)


def get_metrics_port() -> int:
    """Return the port of the Prometheus `/metrics` endpoint.

    Reads `METRICS_PORT`; defaults to 9464, kept separate from the
    application port.
    """
    return int(os.environ.get("METRICS_PORT", str(DEFAULT_METRICS_PORT)))


def get_tracing_enabled() -> bool:
    """Return whether request traces are exported over OTLP.

    True only when `OTEL_TRACES_EXPORTER` is `otlp` and
    `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` is set, as the Helm chart does in
    staging and production. Local runs and tests export nothing by default.
    """
    return os.environ.get("OTEL_TRACES_EXPORTER", "none").lower() == "otlp" and bool(
        os.environ.get("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT")
    )


def get_app_version() -> str:
    """Return the deployed application version for `app_build_info`.

    Reads `APP_VERSION`, which the deploy sets to the commit's short SHA;
    defaults to `unknown` for local development.
    """
    return os.environ.get("APP_VERSION") or DEFAULT_APP_VERSION


def get_app_deployed_at() -> float:
    """Return when this version was deployed, as Unix seconds.

    Reads `APP_DEPLOYED_AT`, written once per deploy by the pipeline, so a
    plain service restart keeps the same value. Defaults to 0 (unknown).
    """
    return _read_unix_seconds("APP_DEPLOYED_AT")


def get_app_commit_timestamp() -> float:
    """Return when the deployed commit was made, as Unix seconds.

    Reads `APP_COMMIT_TIMESTAMP`, taken from GitLab's `CI_COMMIT_TIMESTAMP`.
    Defaults to 0 (unknown).
    """
    return _read_unix_seconds("APP_COMMIT_TIMESTAMP")


def _read_unix_seconds(name: str) -> float:
    """Read a time as Unix seconds or as ISO 8601, GitLab's `CI_COMMIT_TIMESTAMP`.

    A time without a zone counts as UTC. Unset or invalid gives 0 (unknown).
    """
    raw = os.environ.get(name, "").strip()
    try:
        return float(raw)
    except ValueError:
        pass
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return 0.0
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.timestamp()

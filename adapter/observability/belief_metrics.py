"""OpenTelemetry instruments recorded by the BELIEF backend.

Only the OpenTelemetry *API* is used here, so recording is a cheap no-op until
`application.telemetry.start_metrics_server()` installs the SDK and the
Prometheus exporter. Instruments are created once and reused by the web
adapters; core usecases never record metrics themselves.

`belief.http.request.duration` (latency), `http.requests` (traffic) and
`http.request.errors` (errors: 5xx responses) are the team's own golden-signal
metrics, recorded by one middleware in `application.belief_application`.
FastAPI's built-in HTTP metrics (`http_server_request_duration_seconds`,
`http_server_active_requests`) are switched off since week 14, so there is one
metric per thing: ours are the ones the SLOs, dashboards and autoscaler use.

`belief.posts` is an observable gauge that reports a cached post count. The
count is refreshed from PostgreSQL in the background (see
`application.telemetry.refresh_post_count`), never during a scrape, so a slow
or unavailable database cannot delay `/metrics`.

`app_build_info` and the deploy/commit timestamps describe the running build
for the delivery metrics; they are set once at startup.

Every attribute is bounded to a small, known set of values (see
`docs/design.md#metrics`). Never attach usernames, user/post ids or raw URLs:
each distinct value becomes its own Prometheus time series.

AI assistance: the app_build_info and deploy/commit timestamp instruments
(record_build) were written with Claude Code (Anthropic, Oct 2026) and
reviewed, run and tested by the developer; the request and post-count
instruments were written with Claude (Anthropic, Nov 2026) and reviewed, run
and tested by the developer. The schema-ready gauge was written by Sander
Sirge with Claude Code (Claude Opus 5.5, Dec 2026); the connection pool
instruments likewise. See README.md#ai-usage.
"""

from collections.abc import Callable, Iterable, Mapping
from typing import Literal

from opentelemetry import metrics
from opentelemetry.metrics import CallbackOptions, Meter, Observation

METER_NAME = "belief"

# Seconds; the same boundaries FastAPI uses, so both histograms are comparable.
REQUEST_DURATION_BUCKETS_SECONDS = (
    0.005,
    0.01,
    0.025,
    0.05,
    0.075,
    0.1,
    0.25,
    0.5,
    0.75,
    1.0,
    2.5,
    5.0,
    7.5,
    10.0,
)

# Route label for requests no route matched (404s, CORS preflights), so
# scanners probing random paths cannot create new series.
UNMATCHED_ROUTE = "unmatched"

# Health checks called by Kubernetes probes and smoke tests. A 503 from
# `/readyz` while the database is down is the probe working, not a failed user
# request; the readiness and database panels already show it.
HEALTH_CHECK_ROUTES = frozenset({"/health", "/healthz", "/readyz"})

# Methods outside this set are reported as "OTHER" to keep the label bounded.
KNOWN_HTTP_METHODS = frozenset(
    {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}
)

# Bytes, set explicitly: the SDK's default boundaries (0, 5, 10, 25 ... 10000)
# would put nearly every image in the overflow bucket. The top boundary is the
# API's 10 MiB upload limit.
IMAGE_SIZE_BUCKETS_BYTES = (
    10_000,
    50_000,
    100_000,
    250_000,
    500_000,
    1_000_000,
    2_500_000,
    5_000_000,
    10_485_760,
)

VoteDirection = Literal["up", "down"]
LoginResult = Literal["success", "failure"]


class BeliefMetrics:
    """The backend's instruments, created once from a `Meter`."""

    def __init__(self, meter: Meter) -> None:
        """Create every instrument on `meter`.

        Args:
            meter: The meter to create instruments on; tests pass one backed by
                an in-memory reader.
        """
        self._meter = meter
        self.request_duration = meter.create_histogram(
            "belief.http.request.duration",
            unit="s",
            description="Time to handle an HTTP request, by route and method.",
            explicit_bucket_boundaries_advisory=list(REQUEST_DURATION_BUCKETS_SECONDS),
        )
        self.requests = meter.create_counter(
            "http.requests",
            unit="{request}",
            description="Handled HTTP requests, by route, method and status class.",
        )
        self.request_errors = meter.create_counter(
            "http.request.errors",
            unit="{request}",
            description="HTTP requests answered with a 5xx status (server errors).",
        )
        self._post_count: int | None = None
        self.posts = meter.create_observable_gauge(
            "belief.posts",
            callbacks=[self._observe_post_count],
            unit="{post}",
            description="Posts stored in PostgreSQL, refreshed every 60 s.",
        )
        self._schema_ready: Callable[[], bool] | None = None
        self.schema_ready = meter.create_observable_gauge(
            "belief.schema.ready",
            callbacks=[self._observe_schema_ready],
            unit="1",
            description="1 once this process has created the database schema, else 0.",
        )
        self._pool_stats: Callable[[], Mapping[str, int]] | None = None
        self.pool_connections = meter.create_observable_gauge(
            "belief.db.pool.connections",
            callbacks=[self._observe_pool_connections],
            unit="{connection}",
            description="Database connections in the pool, by state (in_use, idle).",
        )
        self.pool_max = meter.create_observable_gauge(
            "belief.db.pool.max",
            callbacks=[self._pool_value("pool_max")],
            unit="{connection}",
            description="Most connections the pool may open.",
        )
        self.pool_waiting = meter.create_observable_gauge(
            "belief.db.pool.waiting",
            callbacks=[self._pool_value("requests_waiting")],
            unit="{request}",
            description="Requests waiting for a free pooled connection right now.",
        )
        self.pool_request_errors = meter.create_observable_counter(
            "belief.db.pool.request.errors",
            callbacks=[self._pool_value("requests_errors")],
            unit="{request}",
            description="Requests that got no pooled connection in time (then 503).",
        )
        self.pool_connection_errors = meter.create_observable_counter(
            "belief.db.pool.connection.errors",
            callbacks=[self._pool_value("connections_errors")],
            unit="{connection}",
            description="Failed attempts to open a new database connection.",
        )
        self.pool_connections_lost = meter.create_observable_counter(
            "belief.db.pool.connections.lost",
            callbacks=[self._pool_value("connections_lost")],
            unit="{connection}",
            description="Pooled connections found broken and replaced.",
        )
        self.votes = meter.create_counter(
            "belief.votes",
            unit="{vote}",
            description="Accepted vote actions on posts, by direction.",
        )
        self.logins = meter.create_counter(
            "belief.logins",
            unit="{login}",
            description="Login attempts, by result.",
        )
        self.websocket_connections = meter.create_up_down_counter(
            "belief.websocket.connections",
            unit="{connection}",
            description="Currently open post-feed WebSocket connections.",
        )
        self.image_upload_size = meter.create_histogram(
            "belief.post.image.size",
            unit="By",
            description="Size of images accepted with new posts.",
            explicit_bucket_boundaries_advisory=list(IMAGE_SIZE_BUCKETS_BYTES),
        )
        self.build_info = meter.create_gauge(
            "app.build.info",
            description="Always 1; the version label names the deployed build.",
        )
        self.deploy_timestamp = meter.create_gauge(
            "app.deploy.timestamp",
            unit="s",
            description="Unix time the running version was deployed.",
        )
        self.commit_timestamp = meter.create_gauge(
            "app.commit.timestamp",
            unit="s",
            description="Unix time of the deployed commit.",
        )

    def record_request(
        self, route: str, method: str, status_code: int, duration_s: float
    ) -> None:
        """Record latency, traffic and, for a 5xx response, an error.

        Only 5xx responses count as errors. 4xx responses such as a visitor's
        401 from `/auth/me` are expected behaviour, not server errors. The
        error counter has no labels: `http_requests_total{status_class="5xx"}`
        already shows which route failed, and an unlabelled series can be
        exported at 0 from startup. Health checks are left out of it, like
        they are left out of the request total in the dashboard's error ratio.

        Args:
            route: The matched route template (e.g. `/posts/{post_id}/upvote`)
                or `UNMATCHED_ROUTE`; never the raw path.
            method: The HTTP method; unknown methods are reported as `OTHER`.
            status_code: The response status; an unhandled exception counts
                as 500.
            duration_s: Wall-clock seconds from receiving the request until
                the response was ready.
        """
        method = method if method in KNOWN_HTTP_METHODS else "OTHER"
        self.request_duration.record(duration_s, {"route": route, "method": method})
        self.requests.add(
            1,
            {
                "route": route,
                "method": method,
                "status_class": f"{status_code // 100}xx",
            },
        )
        if status_code >= 500 and route not in HEALTH_CHECK_ROUTES:
            self.request_errors.add(1)

    def set_post_count(self, count: int) -> None:
        """Store the latest post count; the gauge reports it on the next scrape.

        Args:
            count: Number of rows in the `posts` table.
        """
        self._post_count = count

    def _observe_post_count(self, _options: CallbackOptions) -> Iterable[Observation]:
        """Report the cached post count, or nothing before the first refresh."""
        if self._post_count is None:
            return []
        return [Observation(self._post_count)]

    def watch_schema(self, is_ready: Callable[[], bool]) -> None:
        """Report `is_ready()` as the schema-ready gauge from now on.

        A pod stays NotReady while the schema is missing, which looks the same
        as a database outage on the readiness panels; this gauge tells them
        apart (0 with the database up means the schema statements failed).

        Args:
            is_ready: Cheap, non-blocking check, called on every scrape.
        """
        self._schema_ready = is_ready

    def _observe_schema_ready(self, _options: CallbackOptions) -> Iterable[Observation]:
        """Report 1 or 0, or nothing before `watch_schema` was called."""
        if self._schema_ready is None:
            return []
        return [Observation(int(self._schema_ready()))]

    def watch_pool(self, stats: Callable[[], Mapping[str, int]]) -> None:
        """Report the connection pool's statistics from now on.

        Tells "pool full" (waiting requests, every connection in use, request
        errors rising) apart from "database gone" (connection errors rising,
        the pool shrinking), which both answer 503.

        Args:
            stats: psycopg_pool `get_stats()`-style mapping; cheap and
                non-blocking, called on every scrape. Empty before the pool
                exists, which exports nothing.
        """
        self._pool_stats = stats

    def _current_pool_stats(self) -> Mapping[str, int]:
        return self._pool_stats() if self._pool_stats is not None else {}

    def _observe_pool_connections(
        self, _options: CallbackOptions
    ) -> Iterable[Observation]:
        """Report connections in use and idle, or nothing before the pool exists."""
        stats = self._current_pool_stats()
        if "pool_size" not in stats:
            return []
        idle = stats.get("pool_available", 0)
        return [
            Observation(stats["pool_size"] - idle, {"state": "in_use"}),
            Observation(idle, {"state": "idle"}),
        ]

    def _pool_value(
        self, key: str
    ) -> Callable[[CallbackOptions], Iterable[Observation]]:
        """Build a callback reporting one pool statistic (0 if not counted yet)."""

        def observe(_options: CallbackOptions) -> Iterable[Observation]:
            stats = self._current_pool_stats()
            if not stats:
                return []
            return [Observation(stats.get(key, 0))]

        return observe

    def record_vote(self, direction: VoteDirection) -> None:
        """Count one accepted upvote or downvote action."""
        self.votes.add(1, {"direction": direction})

    def record_login(self, result: LoginResult) -> None:
        """Count one login attempt by its outcome."""
        self.logins.add(1, {"result": result})

    def websocket_opened(self) -> None:
        """Count a newly registered WebSocket connection."""
        self.websocket_connections.add(1)

    def websocket_closed(self) -> None:
        """Remove a WebSocket connection from the open count."""
        self.websocket_connections.add(-1)

    def initialize_series(self) -> None:
        """Export every known counter/gauge series at 0 before the first event.

        OpenTelemetry only exports a series once it has been measured, so
        without this `/metrics` shows no `belief_*` lines until someone votes
        or logs in, and `rate()` has no starting point after a restart.
        """
        for direction in ("up", "down"):
            self.votes.add(0, {"direction": direction})
        for result in ("success", "failure"):
            self.logins.add(0, {"result": result})
        self.websocket_connections.add(0)
        self.request_errors.add(0)

    def record_image_upload(self, size_bytes: int, content_type: str) -> None:
        """Record the size of one accepted post image.

        Args:
            size_bytes: The stored file's size in bytes.
            content_type: One of the four accepted image MIME types, so the
                label stays bounded.
        """
        self.image_upload_size.record(size_bytes, {"content_type": content_type})

    def record_build(
        self, version: str, deployed_at: float, committed_at: float
    ) -> None:
        """Publish which build is running, once at startup.

        The deploy and commit times come from the pipeline, not the process,
        so a service restart does not look like a new deployment. Their
        difference is the deployment's lead time for changes.

        Args:
            version: The deployed commit's short SHA; one value per deploy,
                so the label stays bounded.
            deployed_at: Unix seconds the deploy job ran (0 if unknown).
            committed_at: Unix seconds of the deployed commit (0 if unknown).
        """
        self.build_info.set(1, {"version": version})
        self.deploy_timestamp.set(deployed_at)
        self.commit_timestamp.set(committed_at)


_metrics = BeliefMetrics(metrics.get_meter(METER_NAME))


def get_metrics() -> BeliefMetrics:
    """Return the process-wide instruments.

    Looked up on every call (rather than imported as a constant) so tests can
    swap in instruments backed by an in-memory reader.
    """
    return _metrics

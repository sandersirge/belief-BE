"""OpenTelemetry instruments recorded by the BELIEF backend.

Only the OpenTelemetry *API* is used here, so recording is a cheap no-op until
`application.telemetry.start_metrics_server()` installs the SDK and the
Prometheus exporter. Instruments are created once and reused by the web
adapters; core usecases never record metrics themselves.

HTTP request duration and in-flight requests are not defined here: FastAPI's
built-in OpenTelemetry support records the standard
`http.server.request.duration` histogram and `http.server.active_requests`
gauge, labelled by route template, once the SDK is installed.

`app_build_info` and the deploy/commit timestamps describe the running build
for the delivery metrics; they are set once at startup.

Every attribute is bounded to a small, known set of values (see
`docs/design.md#metrics`). Never attach usernames, user/post ids or raw URLs:
each distinct value becomes its own Prometheus time series.

AI assistance: the app_build_info and deploy/commit timestamp instruments
(record_build) were written with Claude Code (Anthropic, Oct 2026) and
reviewed, run and tested by the developer. See README.md#ai-usage.
"""

from typing import Literal

from opentelemetry import metrics
from opentelemetry.metrics import Meter

METER_NAME = "belief"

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

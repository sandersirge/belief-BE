"""Tests for the app-level request-metrics middleware and the traced paths.

AI assistance: written with Claude (Anthropic, Nov 2026), then reviewed, run
and tested by the developer; the traced-paths test added by Ralf Andreas
Vendel with Claude (Anthropic, Dec 2026). See README.md#ai-usage.
"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from adapter.web.belief.health.health_controller import get_health_check_usecase
from application.belief_application import app, is_untraced
from testsupport.metrics import RecordedMetrics


@pytest.fixture
def client() -> Iterator[TestClient]:
    """A client that returns 500 responses instead of raising server errors.

    Not used as a context manager, so the lifespan (database and metrics
    server) does not run.
    """
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()


def _requests(metrics: RecordedMetrics, route: str, status_class: str) -> float:
    return metrics.value(
        "http.requests", route=route, method="GET", status_class=status_class
    )


def test_requests_are_labelled_by_route_template(
    client: TestClient, recorded_metrics: RecordedMetrics
):
    assert client.get("/health").status_code == 200

    assert _requests(recorded_metrics, "/health", "2xx") == 1
    point = recorded_metrics.histogram(
        "belief.http.request.duration", route="/health", method="GET"
    )
    assert point is not None
    assert point.count == 1


def test_unmatched_paths_share_one_route_label(
    client: TestClient, recorded_metrics: RecordedMetrics
):
    assert client.get("/no/such/path").status_code == 404

    assert _requests(recorded_metrics, "unmatched", "4xx") == 1


def test_unhandled_exceptions_count_as_server_errors(
    client: TestClient, recorded_metrics: RecordedMetrics
):
    def broken_usecase() -> None:
        raise RuntimeError("boom")

    app.dependency_overrides[get_health_check_usecase] = broken_usecase

    assert client.get("/health").status_code == 500

    assert _requests(recorded_metrics, "/health", "5xx") == 1
    # A failing health check is not a failed user request.
    assert recorded_metrics.value("http.request.errors") == 0


@pytest.mark.parametrize(
    ("path", "untraced"),
    [
        ("/healthz", True),
        ("/readyz", True),
        ("/health", True),
        ("/ws/posts", True),
        ("/posts", False),
    ],
)
def test_probes_and_the_live_feed_are_left_out_of_tracing(path: str, untraced: bool):
    assert is_untraced({"type": "http", "path": path}) is untraced

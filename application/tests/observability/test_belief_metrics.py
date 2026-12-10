"""Unit tests for the backend's OpenTelemetry instruments."""

import pytest

from adapter.observability.belief_metrics import (
    IMAGE_SIZE_BUCKETS_BYTES,
    REQUEST_DURATION_BUCKETS_SECONDS,
    get_metrics,
)
from testsupport.metrics import RecordedMetrics


def test_initialized_series_are_exported_at_zero(recorded_metrics: RecordedMetrics):
    get_metrics().initialize_series()

    names = recorded_metrics.series_names()
    assert {
        "belief.votes",
        "belief.logins",
        "belief.websocket.connections",
        "http.request.errors",
    } <= names
    assert recorded_metrics.value("belief.votes", direction="down") == 0
    assert recorded_metrics.value("http.request.errors") == 0
    assert recorded_metrics.value("belief.logins", result="success") == 0


def test_votes_are_counted_per_direction(recorded_metrics: RecordedMetrics):
    metrics = get_metrics()
    metrics.record_vote("up")
    metrics.record_vote("up")
    metrics.record_vote("down")

    assert recorded_metrics.value("belief.votes", direction="up") == 2
    assert recorded_metrics.value("belief.votes", direction="down") == 1


def test_logins_are_counted_per_result(recorded_metrics: RecordedMetrics):
    get_metrics().record_login("success")
    get_metrics().record_login("failure")
    get_metrics().record_login("failure")

    assert recorded_metrics.value("belief.logins", result="success") == 1
    assert recorded_metrics.value("belief.logins", result="failure") == 2


def test_websocket_gauge_goes_up_and_down(recorded_metrics: RecordedMetrics):
    metrics = get_metrics()
    metrics.websocket_opened()
    metrics.websocket_opened()
    metrics.websocket_closed()

    assert recorded_metrics.value("belief.websocket.connections") == 1


def test_image_sizes_use_explicit_byte_buckets(recorded_metrics: RecordedMetrics):
    get_metrics().record_image_upload(123_456, "image/png")

    point = recorded_metrics.histogram(
        "belief.post.image.size", content_type="image/png"
    )

    assert point is not None
    assert (point.count, point.sum) == (1, 123_456)
    assert tuple(point.explicit_bounds) == IMAGE_SIZE_BUCKETS_BYTES
    # 123 456 B falls in the (100 000, 250 000] bucket, not the overflow bucket.
    assert point.bucket_counts[IMAGE_SIZE_BUCKETS_BYTES.index(250_000)] == 1


def test_build_info_names_the_version_and_its_pipeline_timestamps(
    recorded_metrics: RecordedMetrics,
):
    get_metrics().record_build("e6451a4", 1_760_900_000, 1_760_890_000)

    assert recorded_metrics.value("app.build.info", version="e6451a4") == 1
    assert recorded_metrics.value("app.deploy.timestamp") == 1_760_900_000
    assert recorded_metrics.value("app.commit.timestamp") == 1_760_890_000


def test_requests_record_latency_and_traffic(recorded_metrics: RecordedMetrics):
    get_metrics().record_request("/posts", "GET", 200, 0.042)
    get_metrics().record_request("/posts", "GET", 304, 0.001)

    point = recorded_metrics.histogram(
        "belief.http.request.duration", route="/posts", method="GET"
    )
    assert point is not None
    assert point.count == 2
    assert tuple(point.explicit_bounds) == REQUEST_DURATION_BUCKETS_SECONDS
    assert (
        recorded_metrics.value(
            "http.requests", route="/posts", method="GET", status_class="2xx"
        )
        == 1
    )
    assert (
        recorded_metrics.value(
            "http.requests", route="/posts", method="GET", status_class="3xx"
        )
        == 1
    )


@pytest.mark.parametrize(
    ("status", "status_class"), [(401, "4xx"), (404, "4xx"), (503, "5xx")]
)
def test_status_codes_are_grouped_by_class(
    recorded_metrics: RecordedMetrics, status: int, status_class: str
):
    get_metrics().record_request("/auth/me", "GET", status, 0.01)

    assert (
        recorded_metrics.value(
            "http.requests",
            route="/auth/me",
            method="GET",
            status_class=status_class,
        )
        == 1
    )


@pytest.mark.parametrize(("status", "errors"), [(200, 0), (404, 0), (500, 1), (503, 1)])
def test_only_5xx_responses_count_as_errors(
    recorded_metrics: RecordedMetrics, status: int, errors: int
):
    get_metrics().record_request("/posts", "GET", status, 0.01)

    assert recorded_metrics.value("http.request.errors") == errors


@pytest.mark.parametrize("route", ["/health", "/healthz", "/readyz"])
def test_failed_health_checks_are_not_errors(
    recorded_metrics: RecordedMetrics, route: str
):
    get_metrics().record_request(route, "GET", 503, 0.01)

    assert recorded_metrics.value("http.request.errors") == 0
    assert (
        recorded_metrics.value(
            "http.requests", route=route, method="GET", status_class="5xx"
        )
        == 1
    )


def test_unknown_methods_share_one_label(recorded_metrics: RecordedMetrics):
    get_metrics().record_request("unmatched", "BREW", 405, 0.01)

    assert (
        recorded_metrics.value(
            "http.requests", route="unmatched", method="OTHER", status_class="4xx"
        )
        == 1
    )


def test_post_count_is_absent_until_first_refresh(recorded_metrics: RecordedMetrics):
    assert "belief.posts" not in recorded_metrics.series_names()

    get_metrics().set_post_count(12)

    assert recorded_metrics.value("belief.posts") == 12


def test_schema_ready_follows_the_watched_check(recorded_metrics: RecordedMetrics):
    assert "belief.schema.ready" not in recorded_metrics.series_names()
    ready = [False]

    get_metrics().watch_schema(lambda: ready[0])
    assert recorded_metrics.value("belief.schema.ready") == 0

    ready[0] = True
    assert recorded_metrics.value("belief.schema.ready") == 1


def test_pool_metrics_are_absent_until_the_pool_exists(
    recorded_metrics: RecordedMetrics,
):
    get_metrics().watch_pool(dict)

    assert not any(
        name.startswith("belief.db.pool") for name in recorded_metrics.series_names()
    )


def test_pool_metrics_report_the_pool_statistics(recorded_metrics: RecordedMetrics):
    stats = {"pool_max": 10, "pool_size": 4, "pool_available": 1}
    get_metrics().watch_pool(lambda: stats)

    assert recorded_metrics.value("belief.db.pool.connections", state="in_use") == 3
    assert recorded_metrics.value("belief.db.pool.connections", state="idle") == 1
    assert recorded_metrics.value("belief.db.pool.max") == 10
    # psycopg_pool leaves counters out until they are first counted: still 0.
    assert "belief.db.pool.request.errors" in recorded_metrics.series_names()
    assert recorded_metrics.value("belief.db.pool.waiting") == 0
    assert recorded_metrics.value("belief.db.pool.request.errors") == 0

    stats.update(requests_waiting=2, requests_errors=5, connections_errors=1)
    stats["connections_lost"] = 2

    assert recorded_metrics.value("belief.db.pool.waiting") == 2
    assert recorded_metrics.value("belief.db.pool.request.errors") == 5
    assert recorded_metrics.value("belief.db.pool.connection.errors") == 1
    assert recorded_metrics.value("belief.db.pool.connections.lost") == 2

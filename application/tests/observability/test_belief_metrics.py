"""Unit tests for the backend's OpenTelemetry instruments."""

from adapter.observability.belief_metrics import (
    IMAGE_SIZE_BUCKETS_BYTES,
    get_metrics,
)
from testsupport.metrics import RecordedMetrics


def test_initialized_series_are_exported_at_zero(recorded_metrics: RecordedMetrics):
    get_metrics().initialize_series()

    names = recorded_metrics.series_names()
    assert {"belief.votes", "belief.logins", "belief.websocket.connections"} <= names
    assert recorded_metrics.value("belief.votes", direction="down") == 0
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

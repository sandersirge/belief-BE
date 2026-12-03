"""Tests for the Prometheus `/metrics` endpoint served on its own port."""

import asyncio
import urllib.request
from collections.abc import Iterator
from unittest.mock import MagicMock

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from opentelemetry.trace import SpanKind

from adapter.observability.belief_metrics import METER_NAME, BeliefMetrics
from application import telemetry
from application.telemetry import (
    MetricsServer,
    refresh_post_count,
    start_metrics_server,
)


@pytest.fixture
def metrics_server(monkeypatch: pytest.MonkeyPatch) -> Iterator[MetricsServer]:
    """A loopback metrics server on a free port, without touching global state."""
    set_meter_provider = MagicMock()
    monkeypatch.setattr(telemetry.metrics, "set_meter_provider", set_meter_provider)
    server = start_metrics_server("127.0.0.1", 0)
    set_meter_provider.assert_called_once_with(server.provider)
    yield server
    server.shutdown()


def _scrape(server: MetricsServer) -> str:
    url = f"http://127.0.0.1:{server.port}/metrics"
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.read().decode("utf-8")


def test_metrics_are_served_in_prometheus_text_format(metrics_server: MetricsServer):
    metrics = BeliefMetrics(metrics_server.provider.get_meter(METER_NAME))
    metrics.record_vote("up")
    metrics.record_login("failure")
    metrics.websocket_opened()
    metrics.record_image_upload(2048, "image/jpeg")

    body = _scrape(metrics_server)

    for family, kind in [
        ("belief_votes_total", "counter"),
        ("belief_logins_total", "counter"),
        ("belief_websocket_connections", "gauge"),
        ("belief_post_image_size_bytes", "histogram"),
    ]:
        assert f"# HELP {family} " in body
        assert f"# TYPE {family} {kind}" in body
    assert 'belief_votes_total{direction="up"' in body
    assert 'service_name="belief-backend"' in body


def test_build_info_is_exported_under_its_prometheus_names(
    metrics_server: MetricsServer,
):
    metrics = BeliefMetrics(metrics_server.provider.get_meter(METER_NAME))
    metrics.record_build("e6451a4", 1_760_900_000, 1_760_890_000)

    body = _scrape(metrics_server)

    for family in (
        "app_build_info",
        "app_deploy_timestamp_seconds",
        "app_commit_timestamp_seconds",
    ):
        assert f"# TYPE {family} gauge" in body
    assert 'app_build_info{otel_scope_name="belief"' in body
    assert 'version="e6451a4"' in body


def test_values_change_between_scrapes(metrics_server: MetricsServer):
    metrics = BeliefMetrics(metrics_server.provider.get_meter(METER_NAME))
    metrics.record_vote("down")
    first = _scrape(metrics_server)
    metrics.record_vote("down")
    second = _scrape(metrics_server)

    def votes(body: str) -> float:
        line = next(
            line
            for line in body.splitlines()
            if line.startswith('belief_votes_total{direction="down"')
        )
        return float(line.rsplit(" ", 1)[1])

    assert (votes(first), votes(second)) == (1.0, 2.0)


def test_server_binds_only_the_requested_interface(metrics_server: MetricsServer):
    assert metrics_server.server.server_address[0] == "127.0.0.1"


async def _run_refresher(metrics_: BeliefMetrics, counts: list[object]) -> None:
    """Run the refresher until it has asked for every queued count."""
    calls = iter(counts)

    def count_posts() -> int:
        value = next(calls)
        if isinstance(value, Exception):
            raise value
        return int(value)  # type: ignore[call-overload]

    task = asyncio.create_task(refresh_post_count(metrics_, count_posts, 0))
    for _ in counts:
        await asyncio.sleep(0.01)
    task.cancel()


def test_post_count_refresh_keeps_last_value_on_failure():
    metrics_ = MagicMock(spec=BeliefMetrics)

    asyncio.run(_run_refresher(metrics_, [3, ConnectionError("db down")]))

    metrics_.set_post_count.assert_called_once_with(3)


def test_request_root_sampler_traces_requests_and_their_queries_only():
    exporter = InMemorySpanExporter()
    provider = telemetry.build_tracer_provider(exporter)
    tracer = provider.get_tracer("test")

    with tracer.start_as_current_span("SELECT", kind=SpanKind.CLIENT):
        pass  # a query outside any request, like the readiness probe's
    with (
        tracer.start_as_current_span("GET /posts", kind=SpanKind.SERVER),
        tracer.start_as_current_span("SELECT", kind=SpanKind.CLIENT),
    ):
        pass
    provider.force_flush()

    names = [(span.name, span.kind) for span in exporter.get_finished_spans()]
    assert names == [("SELECT", SpanKind.CLIENT), ("GET /posts", SpanKind.SERVER)]
    provider.shutdown()


def test_tracer_provider_takes_the_service_name_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("OTEL_SERVICE_NAME", "backend-staging")

    provider = telemetry.build_tracer_provider(InMemorySpanExporter())

    assert provider.resource.attributes["service.name"] == "backend-staging"
    provider.shutdown()


def test_start_and_stop_tracing_install_and_remove_the_pipeline(
    monkeypatch: pytest.MonkeyPatch,
):
    set_tracer_provider = MagicMock()
    instrumentor = MagicMock()
    monkeypatch.setattr(telemetry.trace, "set_tracer_provider", set_tracer_provider)
    monkeypatch.setattr(telemetry, "PsycopgInstrumentor", lambda: instrumentor)
    monkeypatch.setattr(telemetry, "OTLPSpanExporter", InMemorySpanExporter)

    provider = telemetry.start_tracing()
    telemetry.stop_tracing(provider)

    set_tracer_provider.assert_called_once_with(provider)
    instrumentor.instrument.assert_called_once_with(tracer_provider=provider)
    instrumentor.uninstrument.assert_called_once_with()

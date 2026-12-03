"""OpenTelemetry SDK setup: Prometheus metrics and OTLP request traces.

Kept in the composition layer because it chooses concrete infrastructure (the
OpenTelemetry SDK, the Prometheus exporter, the OTLP span exporter and an HTTP
listener); the instruments and spans themselves live in `adapter.observability`
and only depend on the OpenTelemetry API.

Traces (week 14): FastAPI's built-in telemetry creates one SERVER span per
request, the psycopg instrumentation adds every query as a child span, and the
SDK sends them to VictoriaTraces over OTLP/HTTP. Only requests start traces:
background database work (readiness probes, the post-count refresh, the
`LISTEN` listener) is dropped by `RequestRootSampler`.

AI assistance: the tracing setup (start_tracing, RequestRootSampler) was written
by Ralf Andreas Vendel with Claude (Anthropic, Dec 2026), then reviewed, run and
tested by the developer. See README.md#ai-usage.
"""

import asyncio
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from threading import Thread
from typing import override
from wsgiref.simple_server import WSGIServer

from opentelemetry import metrics, trace
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.exporter.prometheus import PrometheusMetricReader
from opentelemetry.instrumentation.psycopg import PsycopgInstrumentor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter
from opentelemetry.sdk.trace.sampling import (
    Decision,
    ParentBased,
    Sampler,
    SamplingResult,
)
from opentelemetry.trace import Link, SpanKind, TraceState
from opentelemetry.util.types import Attributes
from prometheus_client import (
    GC_COLLECTOR,
    PLATFORM_COLLECTOR,
    PROCESS_COLLECTOR,
    CollectorRegistry,
    start_http_server,
)

from adapter.observability.belief_metrics import BeliefMetrics

SERVICE = "belief-backend"
POST_COUNT_REFRESH_SECONDS = 60.0

logger = logging.getLogger(__name__)


@dataclass
class MetricsServer:
    """A running `/metrics` listener and the SDK pipeline that feeds it."""

    provider: MeterProvider
    registry: CollectorRegistry
    server: WSGIServer
    thread: Thread

    @property
    def port(self) -> int:
        """The bound port; useful when started on port 0."""
        return int(self.server.server_port)

    def shutdown(self) -> None:
        """Stop serving and flush the SDK pipeline."""
        self.server.shutdown()
        self.server.server_close()
        self.provider.shutdown()


async def refresh_post_count(
    metrics_: BeliefMetrics,
    count_posts: Callable[[], int],
    interval_s: float = POST_COUNT_REFRESH_SECONDS,
) -> None:
    """Refresh the cached `belief_posts` value until cancelled.

    The query runs in a worker thread, off the event loop, and never during a
    scrape. A failed query is logged and the previous value is kept, so a
    database outage shows up as a stale count rather than a broken `/metrics`.

    Args:
        metrics_: The instruments whose post count to update.
        count_posts: Returns the number of stored posts.
        interval_s: Seconds between refreshes.
    """
    while True:
        try:
            metrics_.set_post_count(await asyncio.to_thread(count_posts))
        except Exception:
            logger.warning("Could not refresh the post count", exc_info=True)
        await asyncio.sleep(interval_s)


def build_meter_provider(registry: CollectorRegistry) -> MeterProvider:
    """Create an SDK `MeterProvider` exporting into a Prometheus `registry`."""
    reader = PrometheusMetricReader(registry=registry)
    return MeterProvider(
        resource=Resource.create({SERVICE_NAME: SERVICE}),
        metric_readers=[reader],
    )


def start_metrics_server(host: str, port: int) -> MetricsServer:
    """Install the SDK globally and serve `/metrics` on its own port.

    The registry is dedicated to this server (not prometheus_client's global
    one) and also carries the standard process, platform and garbage-collector
    collectors. Instruments created through the OpenTelemetry API before this
    call start recording once the global provider is set.

    Args:
        host: Interface to bind; loopback in every environment by default.
        port: Port to bind, separate from the application port.

    Returns:
        MetricsServer: Handle used to shut the listener down.
    """
    registry = CollectorRegistry()
    for collector in (PROCESS_COLLECTOR, PLATFORM_COLLECTOR, GC_COLLECTOR):
        registry.register(collector)
    provider = build_meter_provider(registry)
    metrics.set_meter_provider(provider)
    server, thread = start_http_server(port, addr=host, registry=registry)
    return MetricsServer(
        provider=provider, registry=registry, server=server, thread=thread
    )


class RequestRootSampler(Sampler):
    """Start a trace only for an incoming request (a SERVER span).

    Used as the root sampler of `ParentBased`, so every span inside a request
    (queries, the `cast-vote` span) follows its request. A database query
    outside any request would otherwise start a trace of its own: the
    readiness probe every 5 s, the post-count refresh every minute and the
    `LISTEN` listener would hide the real requests.
    """

    @override
    def should_sample(
        self,
        parent_context: Context | None,
        trace_id: int,
        name: str,
        kind: SpanKind | None = None,
        attributes: Attributes = None,
        links: Sequence[Link] | None = None,
        trace_state: TraceState | None = None,
    ) -> SamplingResult:
        """Record and export SERVER spans; drop every other root span."""
        if kind is SpanKind.SERVER:
            return SamplingResult(Decision.RECORD_AND_SAMPLE, attributes, trace_state)
        return SamplingResult(Decision.DROP, None, trace_state)

    @override
    def get_description(self) -> str:
        """Name shown in the SDK's sampler description."""
        return "RequestRootSampler"


def build_tracer_provider(exporter: SpanExporter) -> TracerProvider:
    """Create an SDK `TracerProvider` that batches spans into `exporter`.

    The service name comes from `OTEL_SERVICE_NAME` (`backend-staging`,
    `backend-prod`), which `Resource.create` reads from the environment.
    """
    provider = TracerProvider(
        resource=Resource.create(), sampler=ParentBased(root=RequestRootSampler())
    )
    provider.add_span_processor(BatchSpanProcessor(exporter))
    return provider


def start_tracing() -> TracerProvider:
    """Install request tracing globally and trace PostgreSQL queries.

    The OTLP exporter reads its endpoint and protocol from the standard
    `OTEL_EXPORTER_OTLP_TRACES_*` variables set by the Helm chart, so no
    address is in the code. Call only when `config.get_tracing_enabled()`.

    Returns:
        TracerProvider: Shut it down on exit to send the last spans.
    """
    provider = build_tracer_provider(OTLPSpanExporter())
    trace.set_tracer_provider(provider)
    PsycopgInstrumentor().instrument(tracer_provider=provider)
    return provider


def stop_tracing(provider: TracerProvider) -> None:
    """Remove the psycopg instrumentation and flush the remaining spans."""
    PsycopgInstrumentor().uninstrument()
    provider.shutdown()

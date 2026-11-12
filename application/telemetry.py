"""OpenTelemetry SDK setup: serves backend metrics in Prometheus text format.

Kept in the composition layer because it chooses concrete infrastructure (the
OpenTelemetry SDK, the Prometheus exporter and an HTTP listener); the
instruments themselves live in `adapter.observability.belief_metrics` and only
depend on the OpenTelemetry API.
"""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from threading import Thread
from wsgiref.simple_server import WSGIServer

from opentelemetry import metrics
from opentelemetry.exporter.prometheus import PrometheusMetricReader
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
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

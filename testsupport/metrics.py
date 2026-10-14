"""In-memory OpenTelemetry fixture for asserting recorded metrics.

`recorded_metrics` swaps the process-wide instruments for ones backed by an
`InMemoryMetricReader`, so a test sees only what it recorded itself and no
global meter provider is installed.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import (
    HistogramDataPoint,
    InMemoryMetricReader,
    NumberDataPoint,
)

from adapter.observability import belief_metrics
from adapter.observability.belief_metrics import BeliefMetrics


class RecordedMetrics:
    """Read back the values recorded through a test's instruments."""

    def __init__(self, reader: InMemoryMetricReader) -> None:
        self._reader = reader

    def _points(self, name: str) -> list[Any]:
        data = self._reader.get_metrics_data()
        if data is None:
            return []
        return [
            point
            for resource in data.resource_metrics
            for scope in resource.scope_metrics
            for metric in scope.metrics
            if metric.name == name
            for point in metric.data.data_points
        ]

    def series_names(self) -> set[str]:
        """Return the names of every instrument with at least one exported point."""
        data = self._reader.get_metrics_data()
        if data is None:
            return set()
        return {
            metric.name
            for resource in data.resource_metrics
            for scope in resource.scope_metrics
            for metric in scope.metrics
            if metric.data.data_points
        }

    def value(self, name: str, **attributes: str) -> float:
        """Return a counter/up-down counter value for exactly these attributes."""
        for point in self._points(name):
            if isinstance(point, NumberDataPoint) and dict(point.attributes or {}) == (
                attributes
            ):
                return point.value
        return 0

    def histogram(self, name: str, **attributes: str) -> HistogramDataPoint | None:
        """Return the histogram data point for exactly these attributes."""
        for point in self._points(name):
            if isinstance(point, HistogramDataPoint) and dict(
                point.attributes or {}
            ) == (attributes):
                return point
        return None


@pytest.fixture
def recorded_metrics(monkeypatch: pytest.MonkeyPatch) -> Iterator[RecordedMetrics]:
    """Record this test's metrics into an isolated in-memory reader."""
    reader = InMemoryMetricReader()
    provider = MeterProvider(metric_readers=[reader])
    monkeypatch.setattr(
        belief_metrics,
        "_metrics",
        BeliefMetrics(provider.get_meter(belief_metrics.METER_NAME)),
    )
    yield RecordedMetrics(reader)
    provider.shutdown()

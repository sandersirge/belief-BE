"""In-memory OpenTelemetry fixture for asserting recorded spans.

`recorded_spans` points the backend's custom spans at a tracer backed by an
`InMemorySpanExporter`, so a test sees only the spans it caused and no global
tracer provider is installed.

AI assistance: written by Ralf Andreas Vendel with Claude (Anthropic, Dec 2026),
then reviewed, run and tested by the developer. See README.md#ai-usage.
"""

from collections.abc import Iterator

import pytest
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from opentelemetry.trace import Tracer

from adapter.observability import belief_tracing


class RecordedSpans:
    """Read back the spans a test finished."""

    def __init__(
        self, exporter: InMemorySpanExporter, provider: TracerProvider
    ) -> None:
        self._exporter = exporter
        self.provider = provider

    def named(self, name: str) -> list[ReadableSpan]:
        """Return every finished span with this name, oldest first."""
        return [
            span for span in self._exporter.get_finished_spans() if span.name == name
        ]


@pytest.fixture
def recorded_spans(monkeypatch: pytest.MonkeyPatch) -> Iterator[RecordedSpans]:
    """Record this test's custom spans into an isolated in-memory exporter."""
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))

    def get_tracer(name: str) -> Tracer:
        return provider.get_tracer(name)

    monkeypatch.setattr(belief_tracing.trace, "get_tracer", get_tracer)
    yield RecordedSpans(exporter, provider)
    provider.shutdown()

"""Tests for the backend's custom `cast-vote` span.

AI assistance: written by Ralf Andreas Vendel with Claude (Anthropic, Dec 2026),
then reviewed, run and tested by the developer. See README.md#ai-usage.
"""

import pytest
from opentelemetry.trace import StatusCode

from adapter.observability.belief_tracing import (
    CAST_VOTE_SPAN,
    cast_vote_span,
    vote_result,
)
from testsupport.traces import RecordedSpans


@pytest.mark.parametrize(
    ("user_vote", "direction", "expected"),
    [("up", "up", "recorded"), ("down", "down", "recorded"), (None, "up", "removed")],
)
def test_vote_result_reads_the_voters_vote_after_the_toggle(
    user_vote: str | None, direction: str, expected: str
):
    assert vote_result(user_vote, direction) == expected  # type: ignore[arg-type]


def test_cast_vote_span_is_a_child_of_the_request_span(recorded_spans: RecordedSpans):
    tracer = recorded_spans.provider.get_tracer("test")
    with (
        tracer.start_as_current_span("POST /posts/{post_id}/upvote") as request,
        cast_vote_span(7, "up") as span,
    ):
        span.set_attribute("vote.result", "recorded")

    [vote] = recorded_spans.named(CAST_VOTE_SPAN)
    assert vote.parent is not None
    assert vote.parent.span_id == request.get_span_context().span_id
    assert dict(vote.attributes or {}) == {
        "post.id": 7,
        "vote.direction": "up",
        "vote.result": "recorded",
    }
    assert vote.status.status_code is StatusCode.UNSET


def test_cast_vote_span_records_an_error_and_raises_it(recorded_spans: RecordedSpans):
    with pytest.raises(RuntimeError), cast_vote_span(7, "down"):
        raise RuntimeError("database gone")

    [vote] = recorded_spans.named(CAST_VOTE_SPAN)
    assert vote.status.status_code is StatusCode.ERROR
    assert vote.status.description == "RuntimeError"
    [event] = vote.events
    assert event.name == "exception"
    assert (event.attributes or {})["exception.message"] == "database gone"

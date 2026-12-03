"""Custom trace spans recorded by the BELIEF backend.

FastAPI creates one span per HTTP request and the psycopg instrumentation one
per query (see `application.telemetry`). The spans here wrap business logic, so
a trace also says *what* happened, not only how long each query took.

Only the OpenTelemetry *API* is used: without the SDK (local runs, tests that
do not install a provider) the spans are no-ops.

Span attributes may carry ids such as `post.id`: each span is stored on its
own, so that costs nothing. Metric attributes may not (see
`adapter.observability.belief_metrics`). Never put passwords, tokens or other
personal data into an attribute.

AI assistance: written by Ralf Andreas Vendel with Claude (Anthropic, Dec 2026),
then reviewed, run and tested by the developer. See README.md#ai-usage.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Literal

from opentelemetry import trace
from opentelemetry.trace import Span, Status, StatusCode

from adapter.observability.belief_metrics import VoteDirection

TRACER_NAME = "belief.posts"
CAST_VOTE_SPAN = "cast-vote"

# What a vote did: "recorded" (new or switched), "removed" (the same vote
# again toggles it off) or "not_found" (no visible post with that id).
VoteResult = Literal["recorded", "removed", "not_found"]


def vote_result(user_vote: str | None, direction: VoteDirection) -> VoteResult:
    """Classify a vote from the voter's own vote after it was applied.

    Args:
        user_vote: The voter's vote on the post after the vote, `None` if the
            vote was toggled off.
        direction: The direction that was voted.

    Returns:
        VoteResult: "recorded" when the post now carries this vote, else
        "removed".
    """
    return "recorded" if user_vote == direction else "removed"


@contextmanager
def cast_vote_span(post_id: int, direction: VoteDirection) -> Iterator[Span]:
    """Trace one vote as a `cast-vote` span inside the request's trace.

    The span carries `post.id` and `vote.direction`; the caller adds
    `vote.result` once it knows it. An exception marks the span as failed,
    with the exception recorded as a span event, and is raised again.

    Args:
        post_id: The post voted on.
        direction: "up" or "down".

    Yields:
        Span: The active span, for setting `vote.result`.
    """
    tracer = trace.get_tracer(TRACER_NAME)
    with tracer.start_as_current_span(
        CAST_VOTE_SPAN,
        attributes={"post.id": post_id, "vote.direction": direction},
        record_exception=False,
        set_status_on_exception=False,
    ) as span:
        try:
            yield span
        except Exception as error:
            span.record_exception(error)
            span.set_status(Status(StatusCode.ERROR, type(error).__name__))
            raise

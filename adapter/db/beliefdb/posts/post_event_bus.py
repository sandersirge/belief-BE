"""PostgreSQL LISTEN/NOTIFY transport for post feed events.

AI assistance: implemented with GitHub Copilot (GPT-6) by Georg Lumila, then
reviewed and tested by the developer. The growing reconnect pause was added by
Sander Sirge with Claude Code (Claude Opus 5.5, Dec 2026). See
README.md#ai-usage.
"""

import json
import logging
import random
from collections.abc import Callable
from threading import Event

import psycopg

from adapter.db.beliefdb.connection import get_connection
from application.config import get_database_url

_CHANNEL = "post_events"
_CONNECT_TIMEOUT_SECONDS = 2
# The pause before reconnecting doubles with every failed try, up to the maximum.
_RECONNECT_DELAY_SECONDS = 1
_RECONNECT_MAX_DELAY_SECONDS = 5
_NOTIFY_TIMEOUT_SECONDS = 1
_EVENT_TYPES = {"post.created", "post.updated"}

logger = logging.getLogger(__name__)


def publish_post_event(event_type: str, post_id: int) -> None:
    """Publish a compact post event after its database change has committed."""
    payload = json.dumps(
        {"event_type": event_type, "post_id": post_id}, separators=(",", ":")
    )
    try:
        # A pooled connection; PostgreSQL sends the notification on commit.
        with get_connection(timeout=_CONNECT_TIMEOUT_SECONDS) as connection:
            connection.execute("SELECT pg_notify(%s, %s)", (_CHANNEL, payload))
            connection.commit()
    except psycopg.Error:
        logger.exception("Unable to publish a post event through PostgreSQL")


def listen_for_post_events(
    on_event: Callable[[str, int], None],
    stop_event: Event,
    ready_event: Event,
    on_reconnect: Callable[[], None] | None = None,
) -> None:
    """Listen for post events, reconnecting after database interruptions.

    The pause before a new try doubles from 1 s to 5 s and is shortened by up to
    half at random, so the pods do not all reconnect to a recovering database at
    once. A successful `LISTEN` starts again from the first pause.

    Args:
        on_event: Called with the event type and post id of each notification.
        stop_event: Ends the loop when set, also during a pause.
        ready_event: Set once the first `LISTEN` succeeds.
        on_reconnect: Called after every later `LISTEN`, because events sent in
            between were missed.
    """
    has_listened = False
    delay: float = _RECONNECT_DELAY_SECONDS
    while not stop_event.is_set():
        try:
            with psycopg.connect(
                get_database_url(),
                autocommit=True,
                connect_timeout=_CONNECT_TIMEOUT_SECONDS,
                keepalives=1,
                keepalives_idle=10,
                keepalives_interval=5,
                keepalives_count=3,
            ) as connection:
                connection.execute(f"LISTEN {_CHANNEL}")
                if has_listened and on_reconnect is not None:
                    try:
                        on_reconnect()
                    except Exception:
                        logger.exception(
                            "Unable to request a feed refresh after reconnect"
                        )
                has_listened = True
                delay = _RECONNECT_DELAY_SECONDS
                ready_event.set()
                while not stop_event.is_set():
                    for notification in connection.notifies(
                        timeout=_NOTIFY_TIMEOUT_SECONDS, stop_after=1
                    ):
                        if stop_event.is_set():
                            return
                        try:
                            event = json.loads(notification.payload)
                            event_type = event["event_type"]
                            post_id = event["post_id"]
                            if (
                                event_type not in _EVENT_TYPES
                                or not isinstance(post_id, int)
                                or isinstance(post_id, bool)
                            ):
                                raise ValueError("Invalid post event payload")
                        except json.JSONDecodeError, KeyError, TypeError, ValueError:
                            logger.warning("Ignoring invalid post event notification")
                            continue

                        try:
                            on_event(event_type, post_id)
                        except Exception:
                            logger.exception("Unable to dispatch a post event")
        except psycopg.Error:
            if stop_event.is_set():
                return
            logger.exception("Post event listener disconnected; reconnecting")
            stop_event.wait(random.uniform(delay / 2, delay))  # noqa: S311 -- jitter, not security
            delay = min(delay * 2, _RECONNECT_MAX_DELAY_SECONDS)

"""Create the database schema in the background, until it succeeds once.

The backend used to create its tables in the lifespan, before serving: with
PostgreSQL unreachable the lifespan raised, the process exited, and the pod
restarted over and over (171 restarts in production on 9-10 December 2026).
Now the lifespan only starts this task. The pod serves `/healthz` at once, so
liveness never restarts it for a database outage; `/readyz` answers 503 until
the schema exists and the database answers, so no traffic arrives before.

AI assistance: written by Sander Sirge with Claude Code (Claude Opus 5.5, Dec
2026), then reviewed, run and tested by the developer. See README.md#ai-usage.
"""

import asyncio
import logging
import threading
from collections.abc import Callable, Sequence
from functools import lru_cache

import psycopg

logger = logging.getLogger(__name__)

# Seconds between tries: quick at first, then every 15 s while the outage lasts.
RETRY_DELAYS_S: Sequence[float] = (1, 2, 4, 8, 15)


class SchemaState:
    """Whether this process has created (or found) the schema; thread-safe."""

    def __init__(self) -> None:
        """Start as not ready."""
        self._ready = threading.Event()

    def is_ready(self) -> bool:
        """Return whether the schema exists.

        Returns:
            bool: True once `ensure_schema()` has succeeded in this process.
        """
        return self._ready.is_set()

    def mark_ready(self) -> None:
        """Record that the schema exists."""
        self._ready.set()


@lru_cache(maxsize=1)
def get_schema_state() -> SchemaState:
    """Return this process's schema state, shared by the lifespan and `/readyz`.

    Returns:
        SchemaState: The one instance for this process.
    """
    return SchemaState()


async def create_schema_until_ready(
    ensure_schema: Callable[[], None],
    state: SchemaState,
    delays: Sequence[float] = RETRY_DELAYS_S,
) -> None:
    """Run `ensure_schema` until it succeeds, then mark the schema ready.

    Only database availability errors (`psycopg.OperationalError`: refused
    connection, timeouts, a lock held by another pod) are tried again. Any
    other error is a bug in the schema statements: it is logged and the task
    ends, so the pod stays NotReady and the log says why, instead of retrying
    the same mistake forever.

    Args:
        ensure_schema: Creates the tables and indexes; blocking, so it runs in
            a worker thread.
        state: Marked ready once `ensure_schema` returns.
        delays: Pauses between tries; the last one repeats.
    """
    attempt = 0
    while True:
        try:
            await asyncio.to_thread(ensure_schema)
        except psycopg.OperationalError:
            delay = delays[min(attempt, len(delays) - 1)]
            logger.warning(
                "Database unavailable, creating the schema again in %s s",
                delay,
                exc_info=True,
            )
            attempt += 1
            await asyncio.sleep(delay)
        except Exception:
            logger.exception("Creating the schema failed; the pod stays NotReady")
            return
        else:
            state.mark_ready()
            if attempt:
                logger.info("Schema ready after %d failed tries", attempt)
            return

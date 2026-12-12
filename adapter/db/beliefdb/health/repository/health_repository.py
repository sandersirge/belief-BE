"""The `HealthRepository`: checks that PostgreSQL answers a trivial query.

AI assistance: written with Claude (Anthropic, Nov 2026), then reviewed, run
and tested by the developer. The check through the pool added by Sander Sirge
with Claude Code (Claude Opus 5.5, Dec 2026). See README.md#ai-usage.
"""

import psycopg
from psycopg import Connection
from psycopg_pool import PoolTimeout

from adapter.db.beliefdb.connection import (
    connections_in_use,
    get_connection,
    open_connection,
)

# libpq accepts whole seconds and treats anything below 2 as 2, so a dead or
# unreachable database fails the check after about 2 s.
CONNECT_TIMEOUT_S = 1
# Seconds to wait for a pooled connection. Short, because the check may then open
# its own. The worst case is 0.5 s + 2 s (libpq's minimum) + 1 s for the query =
# 3.5 s, over the probe's 3 s timeout. That takes a database that barely answers,
# so the probe counts a miss either way.
POOL_WAIT_S = 0.5


class HealthRepository:
    """Runs `SELECT 1` against the configured database."""

    def ping(self) -> bool:
        """Return whether a request could reach PostgreSQL right now.

        Asks through the pool, as the requests do. While the primary shuts
        down, it refuses new connections but keeps answering on the pooled
        ones, so the pod stays ready; after an outage the pod is ready only
        once the pool has a working connection again.

        If no pooled connection is free because the requests hold them, the
        pod is busy, not broken, so the check opens a connection of its own
        instead of taking the pod out of service under load. During a failover
        a request can also hold a dead connection; the pod then looks busy,
        the new connection is refused and the check fails. The probe's 6
        allowed misses cover that.

        Every step is time-limited, so a stuck database makes the check fail
        instead of hanging the readiness probe.

        Returns:
            bool: True if `SELECT 1` succeeded, False on any database error.
        """
        try:
            try:
                with get_connection(POOL_WAIT_S) as connection:
                    return self._answers(connection)
            except PoolTimeout:
                if connections_in_use() == 0:
                    return False
            with open_connection(CONNECT_TIMEOUT_S) as connection:
                return self._answers(connection)
        except psycopg.Error:
            return False

    @staticmethod
    def _answers(connection: Connection) -> bool:
        """Return whether the database answers `SELECT 1` within a second."""
        with connection.cursor() as cursor:
            # LOCAL: the setting ends with this transaction.
            cursor.execute("SET LOCAL statement_timeout = '1s'")
            cursor.execute("SELECT 1")
            return cursor.fetchone() == (1,)

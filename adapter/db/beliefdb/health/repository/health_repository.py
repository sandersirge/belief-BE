"""The `HealthRepository`: checks that PostgreSQL answers a trivial query.

AI assistance: written with Claude (Anthropic, Nov 2026), then reviewed, run
and tested by the developer. See README.md#ai-usage.
"""

import psycopg

from adapter.db.beliefdb.connection import open_connection

# libpq accepts whole seconds and treats anything below 2 as 2, so a dead or
# unreachable database fails the check after about 2 s.
CONNECT_TIMEOUT_S = 1


class HealthRepository:
    """Runs `SELECT 1` against the configured database."""

    def ping(self) -> bool:
        """Return whether PostgreSQL accepted a connection and answered.

        Uses a connection of its own, not one from the pool: when every pooled
        connection is busy under load, the probe would otherwise wait behind
        the requests and take the pod out of service while it still works.

        The connection and the query are both time-limited, so a stuck
        database makes the check fail instead of hanging the readiness probe.

        Returns:
            bool: True if `SELECT 1` succeeded, False on any database error.
        """
        try:
            with (
                open_connection(CONNECT_TIMEOUT_S) as connection,
                connection.cursor() as cursor,
            ):
                # LOCAL: the setting ends with this transaction.
                cursor.execute("SET LOCAL statement_timeout = '1s'")
                cursor.execute("SELECT 1")
                return cursor.fetchone() == (1,)
        except psycopg.Error:
            return False

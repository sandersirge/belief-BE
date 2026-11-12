"""Shared PostgreSQL connectivity helper for the `adapter.db.beliefdb` repository
implementations.

Not subdomain-specific, so it lives directly under `adapter.db.beliefdb` rather
than nested in a `posts`/etc. folder.
"""

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg import Connection

from application.config import get_database_url


@contextmanager
def get_connection(connect_timeout: int | None = None) -> Iterator[Connection]:
    """Open a PostgreSQL connection using the configured database URL.

    Args:
        connect_timeout: Seconds to wait for the connection; None keeps
            libpq's default (wait indefinitely). libpq raises values below 2
            to 2.

    Yields:
        Connection: An open psycopg connection, closed automatically on
        exit.
    """
    connection = (
        psycopg.connect(get_database_url())
        if connect_timeout is None
        else psycopg.connect(get_database_url(), connect_timeout=connect_timeout)
    )
    try:
        yield connection
    finally:
        connection.close()

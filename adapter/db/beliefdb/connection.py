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
def get_connection() -> Iterator[Connection]:
    """Open a PostgreSQL connection using the configured database URL.

    Yields:
        Connection: An open psycopg connection, closed automatically on
        exit.
    """
    connection = psycopg.connect(get_database_url())
    try:
        yield connection
    finally:
        connection.close()

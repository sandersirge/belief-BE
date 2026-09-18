"""Application configuration read from environment variables.

Kept deliberately tiny: a single setting (the database connection string) with
a sensible default for local development, so the app runs out of the box
against the local PostgreSQL instance set up per `docs/dev.md`.
"""

import os

DEFAULT_LOCAL_DATABASE_URL = "postgresql://belief:belief@localhost:5432/belief"


def get_database_url() -> str:
    """Return the database connection string to use.

    Reads the `DATABASE_URL` environment variable if set; otherwise falls
    back to the default local development database (see
    `docs/dev.md#set-up-the-local-database-postgresql`).

    Returns:
        str: A PostgreSQL connection string suitable for `psycopg.connect`.
    """
    return os.environ.get("DATABASE_URL", DEFAULT_LOCAL_DATABASE_URL)

"""Integration tests for `PostgresPostsRepository` against a real database.

Unlike `application/tests/belief`, these tests exercise the real PostgreSQL
adapter directly. They're automatically skipped when no database is
reachable, and are explicitly excluded from the `integration-tests` CI job
(see `.gitlab-ci.yml`) until CI runs against a dockerized database. Until
then, this tier is opt-in and only runs where a local database has been set
up per `docs/dev.md`.
"""

from collections.abc import Iterator

import psycopg
import pytest

from adapter.db.beliefdb.connection import get_connection
from adapter.db.beliefdb.posts.repository.postgres_posts_repository import (
    PostgresPostsRepository,
)


def _database_available() -> bool:
    """Check whether the configured PostgreSQL database can be reached."""
    try:
        PostgresPostsRepository().ensure_schema()
    except psycopg.OperationalError:
        return False
    return True


pytestmark = pytest.mark.skipif(
    not _database_available(),
    reason="No reachable PostgreSQL database; see docs/dev.md to set one up locally.",
)


@pytest.fixture(autouse=True)
def _empty_posts_table() -> Iterator[None]:
    """Start each test with empty `posts` and `votes` tables."""
    with get_connection() as connection, connection.cursor() as cursor:
        cursor.execute("TRUNCATE TABLE posts RESTART IDENTITY CASCADE")
        connection.commit()
    yield


def test_create_post_persists_and_can_be_read_back():
    repository = PostgresPostsRepository()
    post = repository.create_post(title="Title", content="Hello", author="Ralf")
    assert repository.get(post.id) == post


def test_list_posts_returns_newest_first():
    repository = PostgresPostsRepository()
    repository.create_post(title="First title", content="First", author="anonymous")
    repository.create_post(title="Second title", content="Second", author="anonymous")
    posts = repository.list_posts("voter-1")
    assert posts[0].content == "Second"
    assert posts[1].content == "First"


def test_upvote_and_downvote_increment_counts():
    repository = PostgresPostsRepository()
    post = repository.create_post(title="Title", content="Vote me", author="anonymous")
    upvoted = repository.upvote(post.id, "voter-1")
    assert upvoted is not None
    assert upvoted.upvotes == 1
    downvoted = repository.downvote(post.id, "voter-2")
    assert downvoted is not None
    assert downvoted.downvotes == 1


def test_create_post_with_image_path_persists():
    repository = PostgresPostsRepository()
    post = repository.create_post(
        title="Title", content="Hello", author="Ralf", image_path="posts/abc.jpg"
    )
    fetched = repository.get(post.id)
    assert fetched is not None
    assert fetched.image_path == "posts/abc.jpg"


def test_upvote_missing_post_returns_none():
    repository = PostgresPostsRepository()
    assert repository.upvote(999999, "voter-1") is None


def test_downvote_missing_post_returns_none():
    repository = PostgresPostsRepository()
    assert repository.downvote(999999, "voter-1") is None

"""Integration tests for `PostgresPostsRepository` against a real database.

Unlike `application/tests/belief`, these tests exercise the real PostgreSQL
adapter directly. They're automatically skipped when no database is
reachable, and are explicitly excluded from the `integration-tests` CI job
(see `.gitlab-ci.yml`) until CI runs against a dockerized database. Until
then, this tier is opt-in and only runs where a local database has been set
up per `docs/dev.md`.
"""

import psycopg
import pytest

from adapter.db.beliefdb.connection import get_connection
from adapter.db.beliefdb.posts.repository.postgres_posts_repository import (
    PostgresPostsRepository,
)

# This suite truncates the `posts`/`votes` tables before every test (see
# `_empty_posts_table` below), so it must never run against a real
# development database. Enforced by requiring the configured database's name
# to end with this suffix; see docs/dev.md for creating `belief_test`.
_REQUIRED_TEST_DATABASE_SUFFIX = "_test"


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
def _empty_posts_table() -> None:
    """Start each test with empty `posts` and `votes` tables.

    Refuses to run (skipping the test instead) unless the configured
    database's name ends in `_test`. This suite issues a `TRUNCATE ...
    CASCADE` on every test, so without this guard, accidentally pointing
    `DATABASE_URL` at a real dev database while running the full test suite
    would silently wipe it — see docs/dev.md for setting up `belief_test`.
    """
    with get_connection() as connection:
        dbname = connection.info.dbname
        if not dbname.endswith(_REQUIRED_TEST_DATABASE_SUFFIX):
            pytest.skip(
                f"Refusing to truncate database {dbname!r}: this suite only "
                f"runs against a database ending in "
                f"{_REQUIRED_TEST_DATABASE_SUFFIX!r} to avoid wiping real "
                "data. Point DATABASE_URL at a dedicated test database "
                "(e.g. belief_test) — see docs/dev.md."
            )
        with connection.cursor() as cursor:
            cursor.execute("TRUNCATE TABLE posts RESTART IDENTITY CASCADE")
            connection.commit()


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


def test_upvote_sets_user_vote_in_the_response():
    repository = PostgresPostsRepository()
    post = repository.create_post(title="Title", content="Vote me", author="anonymous")
    upvoted = repository.upvote(post.id, "voter-1")
    assert upvoted is not None
    assert upvoted.user_vote == "up"


def test_toggling_a_vote_off_clears_user_vote_in_the_response():
    repository = PostgresPostsRepository()
    post = repository.create_post(title="Title", content="Vote me", author="anonymous")
    repository.upvote(post.id, "voter-1")
    toggled_off = repository.upvote(post.id, "voter-1")
    assert toggled_off is not None
    assert toggled_off.user_vote is None


def test_switching_vote_direction_updates_user_vote_in_the_response():
    repository = PostgresPostsRepository()
    post = repository.create_post(title="Title", content="Vote me", author="anonymous")
    repository.upvote(post.id, "voter-1")
    switched = repository.downvote(post.id, "voter-1")
    assert switched is not None
    assert switched.user_vote == "down"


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

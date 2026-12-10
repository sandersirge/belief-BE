"""SQL-level tests for `PostsRepository` against a mocked connection.

The `db` fixture (see `../conftest.py`) stands in for PostgreSQL, so these
tests pin down the statements, parameters, commits and row mapping the
repository relies on, without needing a running database.

AI assistance: the `lock_timeout` assertion and the index-skip test added by
Sander Sirge with GitHub Copilot (Claude Opus 5.5, Dec 2026). The keyset paging
tests added by Sander Sirge with Claude Code (Claude Opus 5.5, Dec 2026). See
README.md#ai-usage.
"""

# ruff: noqa: S608 -- f-strings build expected SQL text to compare; nothing executes

from typing import Any

import pytest

from adapter.db.beliefdb.posts.entity.post_entity import PostEntity
from adapter.db.beliefdb.posts.repository.posts_repository import PostsRepository
from testsupport.database import FakeDb


def _row(**overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": 1,
        "title": "Title",
        "content": "Hello",
        "author": "ada",
        "upvotes": 0,
        "downvotes": 0,
        "image_path": None,
        "owner_id": 7,
        "is_private": False,
        "is_anonymous": False,
    }
    row.update(overrides)
    return row


def test_ensure_schema_creates_auth_posts_and_votes_tables(db: FakeDb):
    PostsRepository().ensure_schema()

    statements = " ".join(db.statements())
    for table in ("users", "user_sessions", "posts", "votes"):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in statements
    assert (
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS title TEXT NOT NULL DEFAULT ''"
        in statements
    )
    assert (
        "ALTER TABLE votes ADD COLUMN IF NOT EXISTS user_id INTEGER "
        "REFERENCES users(id) ON DELETE CASCADE"
    ) in statements
    assert "CREATE UNIQUE INDEX IF NOT EXISTS votes_post_user_idx" in statements
    assert db.connection.commit.call_count == 2


def test_ensure_schema_locks_each_transaction_before_creating_tables(db: FakeDb):
    PostsRepository().ensure_schema()

    statements = db.statements()
    lock = "SELECT pg_advisory_xact_lock(%s)"
    # One lock per transaction (auth tables, then posts and votes), each taken
    # before that transaction's first CREATE and released by its commit.
    assert statements.count(lock) == 2
    first_lock = statements.index(lock)
    second_lock = statements.index(lock, first_lock + 1)
    assert first_lock == 1  # After raising the statement timeout for the wait.
    assert statements[second_lock - 1] == "SET LOCAL statement_timeout = '30s'"
    assert statements[second_lock + 1] == "SET LOCAL lock_timeout = '5s'"
    after_second_lock = statements[second_lock + 2].strip()
    assert after_second_lock.startswith("CREATE TABLE IF NOT EXISTS posts")


def test_ensure_schema_skips_alter_and_index_locks_when_schema_exists(db: FakeDb):
    db.cursor.fetchall.side_effect = [
        [("users_username_lower_idx",), ("user_sessions_expiry_idx",)],
        [
            ("title",),
            ("image_path",),
            ("owner_id",),
            ("is_private",),
            ("is_anonymous",),
        ],
        [("user_id",)],
        [("votes_post_user_idx",)],
    ]

    PostsRepository().ensure_schema()

    assert not any(
        statement.startswith(("ALTER TABLE", "CREATE INDEX", "CREATE UNIQUE INDEX"))
        for statement in db.statements()
    )


@pytest.mark.parametrize(("row", "expected"), [((12,), 12), (None, 0)])
def test_count_posts_counts_every_post(
    db: FakeDb, row: tuple[int] | None, expected: int
):
    db.cursor.fetchone.return_value = row

    assert PostsRepository().count_posts() == expected
    assert db.statements() == ["SELECT count(*) FROM posts"]


def test_create_post_inserts_and_maps_the_returned_row(db: FakeDb):
    db.cursor.fetchone.return_value = _row(image_path="posts/a.png", is_anonymous=True)

    post = PostsRepository().create_post(
        "Title", "Hello", "anonymous", "posts/a.png", owner_id=7, is_anonymous=True
    )

    assert post == PostEntity(**_row(image_path="posts/a.png", is_anonymous=True))
    assert "INSERT INTO posts" in db.statements()[0]
    assert db.params() == [("Title", "Hello", "anonymous", "posts/a.png", 7, True)]
    db.connection.commit.assert_called_once()


def test_create_post_fails_loudly_when_no_row_is_returned(db: FakeDb):
    db.cursor.fetchone.return_value = None

    with pytest.raises(RuntimeError, match="returned no row"):
        PostsRepository().create_post("Title", "Hello", "ada")


@pytest.mark.parametrize(
    ("voter_id", "expected_params"),
    [("7", [7, 7, 7, "7", 7, 21]), ("", [None, None, None, "", None, 21])],
)
def test_list_posts_filters_private_posts_for_the_viewer(
    db: FakeDb, voter_id: str, expected_params: list[object]
):
    db.cursor.fetchall.return_value = [_row(id=2, user_vote="up"), _row(id=1)]

    posts = PostsRepository().list_posts(voter_id, 21)

    assert [post.id for post in posts] == [2, 1]
    assert posts[0].user_vote == "up"
    statement = db.statements()[0]
    assert "(posts.is_private = false OR posts.owner_id = %s)" in statement
    assert "ORDER BY posts.id DESC" in statement
    assert "LIMIT %s" in statement
    assert "posts.id <" not in statement
    assert db.params() == [expected_params]


def test_list_posts_reads_the_page_after_the_cursor(db: FakeDb):
    db.cursor.fetchall.return_value = [_row(id=4)]

    posts = PostsRepository().list_posts("7", 21, before=5)

    assert [post.id for post in posts] == [4]
    assert "AND posts.id < %s" in db.statements()[0]
    assert db.params() == [[7, 7, 7, "7", 7, 5, 21]]


def test_get_maps_a_row_and_returns_none_when_missing(db: FakeDb):
    repository = PostsRepository()
    db.cursor.fetchone.return_value = _row()
    assert repository.get(1) == PostEntity(**_row())

    db.cursor.fetchone.return_value = None
    assert repository.get(999) is None
    assert db.params() == [(1,), (999,)]


def test_get_for_viewer_applies_the_visibility_filter(db: FakeDb):
    repository = PostsRepository()
    db.cursor.fetchone.return_value = _row(is_private=True)
    assert repository.get_for_viewer(1, 7) == PostEntity(**_row(is_private=True))

    db.cursor.fetchone.return_value = None
    assert repository.get_for_viewer(1, None) is None
    assert "posts.is_private = false OR posts.owner_id = %s" in db.statements()[0]
    assert db.params() == [(7, 1, 7), (None, 1, None)]


@pytest.mark.parametrize("direction", ["upvote", "downvote"])
def test_vote_on_a_missing_or_hidden_post_returns_none_without_commit(
    db: FakeDb, direction: str
):
    db.cursor.fetchone.return_value = None

    assert getattr(PostsRepository(), direction)(999, "7") is None
    assert "FOR UPDATE" in db.statements()[0]
    assert db.params() == [(999, 7)]
    db.connection.commit.assert_not_called()


def test_first_account_vote_is_inserted_and_counted(db: FakeDb):
    updated = _row(upvotes=1, user_vote="up")
    db.cursor.fetchone.side_effect = [{"id": 1}, None, updated]

    post = PostsRepository().upvote(1, "7")

    assert post == PostEntity(**updated)
    statements = db.statements()
    assert "WHERE post_id = %s AND user_id = %s FOR UPDATE" in statements[1]
    assert statements[2].startswith("INSERT INTO votes")
    assert db.params()[2] == (1, "account:7", 7, "up")
    assert statements[3] == 'UPDATE posts SET "upvotes" = "upvotes" + 1 WHERE id = %s'
    db.connection.commit.assert_called_once()


@pytest.mark.parametrize(
    ("voter_id", "vote_filter", "vote_params"),
    [
        ("7", "user_id = %s", (1, 7)),
        ("legacy-voter", "voter_id = %s", (1, "legacy-voter")),
    ],
)
def test_repeating_a_vote_removes_it(
    db: FakeDb, voter_id: str, vote_filter: str, vote_params: tuple[object, ...]
):
    db.cursor.fetchone.side_effect = [{"id": 1}, {"direction": "down"}, _row()]

    PostsRepository().downvote(1, voter_id)

    statements = db.statements()
    assert statements[2] == f"DELETE FROM votes WHERE post_id = %s AND {vote_filter}"
    assert db.params()[2] == vote_params
    assert (
        statements[3] == 'UPDATE posts SET "downvotes" = "downvotes" - 1 WHERE id = %s'
    )


@pytest.mark.parametrize(
    ("voter_id", "vote_filter"),
    [("7", "user_id = %s"), ("legacy-voter", "voter_id = %s")],
)
def test_voting_the_opposite_way_switches_the_vote(
    db: FakeDb, voter_id: str, vote_filter: str
):
    db.cursor.fetchone.side_effect = [{"id": 1}, {"direction": "down"}, _row()]

    PostsRepository().upvote(1, voter_id)

    statements = db.statements()
    assert statements[2] == (
        f"UPDATE votes SET direction = %s WHERE post_id = %s AND {vote_filter}"
    )
    assert statements[3] == (
        'UPDATE posts SET "upvotes" = "upvotes" + 1, '
        '"downvotes" = "downvotes" - 1 WHERE id = %s'
    )


def test_legacy_voter_ids_are_stored_without_an_account(db: FakeDb):
    db.cursor.fetchone.side_effect = [{"id": 1}, None, _row()]

    PostsRepository().downvote(1, "legacy-voter")

    params = db.params()
    assert params[0] == (1, None)
    assert params[1] == (1, "legacy-voter")
    assert params[2] == (1, "legacy-voter", None, "down")


def test_vote_returns_none_when_the_post_vanishes_before_the_final_read(db: FakeDb):
    db.cursor.fetchone.side_effect = [{"id": 1}, None, None]

    assert PostsRepository().upvote(1, "7") is None


def test_owner_privacy_update_commits_and_returns_the_owner_view(db: FakeDb):
    db.cursor.rowcount = 1
    db.cursor.fetchone.return_value = _row(is_private=True)

    post = PostsRepository().set_privacy(1, 7, True)

    assert post == PostEntity(**_row(is_private=True))
    assert db.params()[:2] == [(True, 1, 7), (7, 1, 7)]
    db.connection.commit.assert_called_once()


def test_privacy_update_by_a_non_owner_changes_nothing(db: FakeDb):
    db.cursor.rowcount = 0

    assert PostsRepository().set_privacy(1, 8, True) is None
    assert len(db.statements()) == 1
    db.connection.commit.assert_not_called()


@pytest.mark.parametrize(("row", "visible"), [((1,), True), (None, False)])
def test_image_visibility_follows_the_owning_post(
    db: FakeDb, row: tuple[int] | None, visible: bool
):
    db.cursor.fetchone.return_value = row

    assert PostsRepository().can_view_image("posts/a.png", None) is visible
    assert db.params() == [("posts/a.png", None)]

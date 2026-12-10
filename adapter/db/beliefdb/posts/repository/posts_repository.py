"""The `PostsRepository`: PostgreSQL storage for the `posts` and `votes` tables.

Uses the shared `get_connection()` helper and plain parameterized SQL — no
ORM, matching this project's preference for staying minimal until an ORM is
actually needed. Usecase-specific adapters in `adapter.db.belief.posts` wrap
this class, so usecases in `core.belief.posts` never import it directly.
Tests replace it with `create_autospec(PostsRepository)` fixtures rather than a
second in-memory implementation.

AI assistance: developed by Georg Lumila and Ralf Andreas Vendel with GitHub
Copilot (auto mode, GPT-6) assisting, then reviewed and tested by the team. The
`pg_indexes` check in `ensure_schema` added by Sander Sirge with GitHub Copilot
(Claude Opus 5.5, Dec 2026). Keyset paging in `list_posts` added by Sander
Sirge with Claude Code (Claude Opus 5.5, Dec 2026). See README.md#ai-usage.
"""

from typing import Any

from psycopg.rows import dict_row
from psycopg.sql import SQL, Identifier

from adapter.db.beliefdb.auth.repository.auth_repository import AuthRepository
from adapter.db.beliefdb.connection import (
    existing_indexes,
    get_connection,
    lock_schema,
    retry_read,
)
from adapter.db.beliefdb.posts.entity.post_entity import PostEntity

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS posts (
    id SERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    author TEXT NOT NULL,
    upvotes INTEGER NOT NULL DEFAULT 0,
    downvotes INTEGER NOT NULL DEFAULT 0,
    image_path TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    owner_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    is_private BOOLEAN NOT NULL DEFAULT false,
    is_anonymous BOOLEAN NOT NULL DEFAULT false
)
"""

_CREATE_VOTES_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS votes (
    post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    voter_id TEXT NOT NULL,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    direction TEXT NOT NULL CHECK (direction IN ('up', 'down')),
    PRIMARY KEY (post_id, voter_id)
)
"""
_POSTS_COLUMN_MIGRATIONS = (
    (
        "title",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS title TEXT NOT NULL DEFAULT ''",
    ),
    ("image_path", "ALTER TABLE posts ADD COLUMN IF NOT EXISTS image_path TEXT"),
    (
        "owner_id",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS owner_id INTEGER "
        "REFERENCES users(id) ON DELETE SET NULL",
    ),
    (
        "is_private",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS is_private BOOLEAN "
        "NOT NULL DEFAULT false",
    ),
    (
        "is_anonymous",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS is_anonymous BOOLEAN "
        "NOT NULL DEFAULT false",
    ),
)


class PostsRepository:
    """Stores posts in a PostgreSQL `posts` table."""

    def ensure_schema(self) -> None:
        """Create the `posts` and `votes` tables if they don't already exist.

        Adds columns to older tables when they are missing. Existing columns
        are checked through `information_schema` so normal pod starts avoid
        unnecessary `ALTER TABLE` locks. `votes` holds one row per post/voter
        pair and backs the per-voter upvote/downvote toggle behavior.

        Safe to call on every application startup; intentionally plain
        `CREATE TABLE`/`ALTER TABLE ... IF NOT EXISTS` statements rather than
        a migration tool, matching this project's current scale and stated
        preference for simplicity. Each transaction first takes the schema
        advisory lock (`lock_schema`), so several pods starting at once do not
        race on the same `CREATE` statements.
        """
        AuthRepository().ensure_schema()
        with get_connection() as connection, connection.cursor() as cursor:
            lock_schema(cursor)
            cursor.execute(_CREATE_TABLE_SQL)
            cursor.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = current_schema() AND table_name = %s",
                ("posts",),
            )
            posts_columns = {row[0] for row in cursor.fetchall()}
            for column_name, statement in _POSTS_COLUMN_MIGRATIONS:
                if column_name not in posts_columns:
                    cursor.execute(statement)
            cursor.execute(_CREATE_VOTES_TABLE_SQL)
            cursor.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = current_schema() AND table_name = %s",
                ("votes",),
            )
            votes_columns = {row[0] for row in cursor.fetchall()}
            if "user_id" not in votes_columns:
                cursor.execute(
                    "ALTER TABLE votes ADD COLUMN IF NOT EXISTS user_id INTEGER "
                    "REFERENCES users(id) ON DELETE CASCADE"
                )
            if "votes_post_user_idx" not in existing_indexes(
                cursor, ("votes_post_user_idx",)
            ):
                cursor.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS votes_post_user_idx "
                    "ON votes (post_id, user_id) WHERE user_id IS NOT NULL"
                )
            connection.commit()

    def create_post(
        self,
        title: str,
        content: str,
        author: str,
        image_path: str | None = None,
        owner_id: int | None = None,
        is_anonymous: bool = False,
    ) -> PostEntity:
        """Persist a new post and return it.

        Args:
            title: The title of the post.
            content: The text content of the post.
            author: The already-resolved display name.
            image_path: Relative path of the uploaded image, if any.
            owner_id: The owning user id, if the post is account-owned.
            is_anonymous: Whether the display author is hidden as anonymous.

        Returns:
            PostEntity: The newly created post, including its assigned id.
        """
        with (
            get_connection() as connection,
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                INSERT INTO posts
                    (title, content, author, image_path, owner_id, is_anonymous)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id, title, content, author, upvotes, downvotes,
                          image_path, owner_id, is_private, is_anonymous
                """,
                (title, content, author, image_path, owner_id, is_anonymous),
            )
            row: dict[str, Any] | None = cursor.fetchone()
            connection.commit()
            if row is None:
                msg = "INSERT ... RETURNING unexpectedly returned no row"
                raise RuntimeError(msg)
            return PostEntity(**row)

    @retry_read
    def list_posts(
        self, voter_id: str, limit: int, before: int | None = None
    ) -> list[PostEntity]:
        """Return one page of visible posts, newest first, with `voter_id`'s vote.

        Newest first means highest `id` first: ids come from the `SERIAL`
        sequence, so they follow creation order, and the frontend places live
        posts by the same key. Keyset paging: a page holds the posts with an id
        below `before`, so posts created while a client is paging never shift
        the pages it has not read yet, and PostgreSQL reads only `limit` rows
        off the primary key index instead of sorting the whole table.

        Args:
            voter_id: The caller's account id as a string, or an opaque legacy
                voter id; used to determine each post's `user_vote`.
            limit: The most posts to return.
            before: Return only posts with a lower id; None for the newest.

        Returns:
            list[PostEntity]: Public posts plus the caller's own private posts,
                highest id first.
        """
        viewer_id = int(voter_id) if voter_id.isdigit() else None
        params: list[object] = [viewer_id, viewer_id, viewer_id, voter_id, viewer_id]
        keyset = SQL("")
        if before is not None:
            keyset = SQL("AND posts.id < %s")
            params.append(before)
        params.append(limit)
        with (
            get_connection() as connection,
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                SQL("""
                SELECT posts.id,
                       posts.title,
                       posts.content,
                       posts.author,
                       posts.upvotes,
                       posts.downvotes,
                       posts.image_path,
                       posts.owner_id,
                       posts.is_private,
                       posts.is_anonymous,
                       votes.direction AS user_vote
                FROM posts
                         LEFT JOIN votes
                                   ON votes.post_id = posts.id
                                      AND ((%s::integer IS NOT NULL
                                            AND votes.user_id = %s)
                                           OR (%s::integer IS NULL
                                               AND votes.voter_id = %s))
                WHERE (posts.is_private = false OR posts.owner_id = %s)
                  {keyset}
                ORDER BY posts.id DESC
                LIMIT %s
                """).format(keyset=keyset),
                params,
            )
            return [PostEntity(**row) for row in cursor.fetchall()]

    @retry_read
    def count_posts(self) -> int:
        """Return the number of stored posts, for the posts gauge."""
        with get_connection() as connection, connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM posts")
            row = cursor.fetchone()
            return int(row[0]) if row else 0

    @retry_read
    def get(self, post_id: int) -> PostEntity | None:
        """Look up a post by id.

        Args:
            post_id: The id of the post to find.

        Returns:
            PostEntity | None: The matching post, or None if no post has that id.
        """
        with (
            get_connection() as connection,
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT id, title, content, author, upvotes, downvotes, image_path, "
                "owner_id, is_private, is_anonymous "
                "FROM posts WHERE id = %s",
                (post_id,),
            )
            row: dict[str, Any] | None = cursor.fetchone()
            if row is None:
                return None
            return PostEntity(**row)

    @retry_read
    def get_for_viewer(self, post_id: int, viewer_id: int | None) -> PostEntity | None:
        """Look up a post only when it is visible to the viewer."""
        with (
            get_connection() as connection,
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT posts.id, posts.title, posts.content, posts.author,
                       posts.upvotes, posts.downvotes, posts.image_path,
                       posts.owner_id, posts.is_private, posts.is_anonymous,
                       votes.direction AS user_vote
                FROM posts
                LEFT JOIN votes
                  ON votes.post_id = posts.id AND votes.user_id = %s
                WHERE posts.id = %s
                  AND (posts.is_private = false OR posts.owner_id = %s)
                """,
                (viewer_id, post_id, viewer_id),
            )
            row: dict[str, Any] | None = cursor.fetchone()
            return PostEntity(**row) if row else None

    def upvote(self, post_id: int, voter_id: str) -> PostEntity | None:
        """Register an upvote from `voter_id` and return the updated post.

        Voting is a per-voter toggle: if `voter_id` already upvoted this
        post, the vote is removed (toggle-off); if `voter_id` already
        downvoted this post, the vote is switched to an upvote.

        Args:
            post_id: The id of the post to upvote.
            voter_id: Opaque identifier of the voter.

        Returns:
            PostEntity | None: The updated post, or None if no visible post has
                that id.
        """
        return self._register_vote(post_id, voter_id, "up", "upvotes")

    def downvote(self, post_id: int, voter_id: str) -> PostEntity | None:
        """Register a downvote from `voter_id` and return the updated post.

        Mirrors `upvote`: a repeated downvote is removed and an existing
        upvote is switched to a downvote.

        Args:
            post_id: The id of the post to downvote.
            voter_id: Opaque identifier of the voter.

        Returns:
            PostEntity | None: The updated post, or None if no visible post has
                that id.
        """
        return self._register_vote(post_id, voter_id, "down", "downvotes")

    def _register_vote(
        self, post_id: int, voter_id: str, direction: str, column: str
    ) -> PostEntity | None:
        user_id = int(voter_id) if voter_id.isdigit() else None
        stored_voter_id = f"account:{user_id}" if user_id is not None else voter_id
        with (
            get_connection() as connection,
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT id FROM posts WHERE id = %s "
                "AND (is_private = false OR owner_id = %s) FOR UPDATE",
                (post_id, user_id),
            )
            if cursor.fetchone() is None:
                return None

            if user_id is not None:
                cursor.execute(
                    "SELECT direction FROM votes "
                    "WHERE post_id = %s AND user_id = %s FOR UPDATE",
                    (post_id, user_id),
                )
            else:
                cursor.execute(
                    "SELECT direction FROM votes "
                    "WHERE post_id = %s AND voter_id = %s FOR UPDATE",
                    (post_id, stored_voter_id),
                )
            existing: dict[str, Any] | None = cursor.fetchone()

            if existing is None:
                # No previous vote — register a new one.
                cursor.execute(
                    "INSERT INTO votes (post_id, voter_id, user_id, direction) "
                    "VALUES (%s, %s, %s, %s)",
                    (post_id, stored_voter_id, user_id, direction),
                )
                cursor.execute(
                    SQL(
                        "UPDATE posts SET {column} = {column} + 1 WHERE id = %s"
                    ).format(column=Identifier(column)),
                    (post_id,),
                )
            elif existing["direction"] == direction:
                # Same direction clicked again — remove the vote (toggle off).
                if user_id is not None:
                    cursor.execute(
                        "DELETE FROM votes WHERE post_id = %s AND user_id = %s",
                        (post_id, user_id),
                    )
                else:
                    cursor.execute(
                        "DELETE FROM votes WHERE post_id = %s AND voter_id = %s",
                        (post_id, stored_voter_id),
                    )
                cursor.execute(
                    SQL(
                        "UPDATE posts SET {column} = {column} - 1 WHERE id = %s"
                    ).format(column=Identifier(column)),
                    (post_id,),
                )
            else:
                # Opposite direction — switch the vote.
                old_column = "downvotes" if column == "upvotes" else "upvotes"
                if user_id is not None:
                    cursor.execute(
                        "UPDATE votes SET direction = %s "
                        "WHERE post_id = %s AND user_id = %s",
                        (direction, post_id, user_id),
                    )
                else:
                    cursor.execute(
                        "UPDATE votes SET direction = %s "
                        "WHERE post_id = %s AND voter_id = %s",
                        (direction, post_id, stored_voter_id),
                    )
                cursor.execute(
                    SQL(
                        "UPDATE posts SET {column} = {column} + 1, "
                        "{old_column} = {old_column} - 1 WHERE id = %s"
                    ).format(
                        column=Identifier(column), old_column=Identifier(old_column)
                    ),
                    (post_id,),
                )

            cursor.execute(
                """
                SELECT posts.id,
                       posts.title,
                       posts.content,
                       posts.author,
                       posts.upvotes,
                       posts.downvotes,
                       posts.image_path,
                       posts.owner_id,
                       posts.is_private,
                       posts.is_anonymous,
                       votes.direction AS user_vote
                FROM posts
                         LEFT JOIN votes
                                   ON votes.post_id = posts.id
                                      AND ((%s::integer IS NOT NULL
                                            AND votes.user_id = %s)
                                           OR (%s::integer IS NULL
                                               AND votes.voter_id = %s))
                WHERE posts.id = %s
                """,
                (user_id, user_id, user_id, stored_voter_id, post_id),
            )
            row: dict[str, Any] | None = cursor.fetchone()
            connection.commit()
            if row is None:
                return None
            return PostEntity(**row)

    def set_privacy(
        self, post_id: int, owner_id: int, is_private: bool
    ) -> PostEntity | None:
        """Set a post's privacy when it belongs to the caller."""
        with get_connection() as connection, connection.cursor() as cursor:
            cursor.execute(
                "UPDATE posts SET is_private = %s WHERE id = %s AND owner_id = %s",
                (is_private, post_id, owner_id),
            )
            if cursor.rowcount != 1:
                return None
            connection.commit()
        return self.get_for_viewer(post_id, owner_id)

    @retry_read
    def can_view_image(self, image_path: str, viewer_id: int | None) -> bool:
        """Check whether this viewer may access an uploaded post image."""
        with get_connection() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT 1 FROM posts
                WHERE image_path = %s
                  AND (is_private = false OR owner_id = %s)
                LIMIT 1
                """,
                (image_path, viewer_id),
            )
            return cursor.fetchone() is not None

"""PostgreSQL-backed implementation of the `PostsRepository` port.

Uses the shared `get_connection()` helper and plain parameterized SQL — no
ORM, matching this project's preference for staying minimal until an ORM is
actually needed.
"""

from typing import Any

from psycopg.rows import dict_row
from psycopg.sql import SQL, Identifier

from adapter.db.beliefdb.connection import get_connection
from adapter.db.beliefdb.posts.entity.post_entity import PostEntity
from adapter.db.beliefdb.posts.repository.posts_repository import PostsRepository

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS posts (
    id SERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    author TEXT NOT NULL,
    upvotes INTEGER NOT NULL DEFAULT 0,
    downvotes INTEGER NOT NULL DEFAULT 0,
    image_path TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""

_CREATE_VOTES_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS votes (
    post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    voter_id TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('up', 'down')),
    PRIMARY KEY (post_id, voter_id)
)
"""


class PostgresPostsRepository(PostsRepository):
    """Stores posts in a PostgreSQL `posts` table."""

    def ensure_schema(self) -> None:
        """Create the `posts` and `votes` tables if they don't already exist.

        Also adds the `title` and `image_path` columns to `posts` via
        `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` for older tables that
        pre-date them. `votes` holds one row per post/voter pair and backs
        the per-voter upvote/downvote toggle behavior.

        Safe to call on every application startup; intentionally plain
        `CREATE TABLE`/`ALTER TABLE ... IF NOT EXISTS` statements rather than
        a migration tool, matching this project's current scale and stated
        preference for simplicity.
        """
        with get_connection() as connection, connection.cursor() as cursor:
            cursor.execute(_CREATE_TABLE_SQL)
            cursor.execute(
                "ALTER TABLE posts ADD COLUMN IF NOT EXISTS title TEXT NOT NULL "
                "DEFAULT ''"
            )
            cursor.execute("ALTER TABLE posts ADD COLUMN IF NOT EXISTS image_path TEXT")
            cursor.execute(_CREATE_VOTES_TABLE_SQL)
            connection.commit()

    def create_post(
        self, title: str, content: str, author: str, image_path: str | None = None
    ) -> PostEntity:
        """Persist a new post and return it.

        Args:
            title: The title of the post.
            content: The text content of the post.
            author: The already-resolved display name.
            image_path: Relative path of the uploaded image, if any.

        Returns:
            PostEntity: The newly created post, including its assigned id.
        """
        with (
            get_connection() as connection,
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                INSERT INTO posts (title, content, author, image_path)
                VALUES (%s, %s, %s, %s)
                RETURNING id, title, content, author, upvotes, downvotes, image_path
                """,
                (title, content, author, image_path),
            )
            row: dict[str, Any] | None = cursor.fetchone()
            connection.commit()
            if row is None:
                msg = "INSERT ... RETURNING unexpectedly returned no row"
                raise RuntimeError(msg)
            return PostEntity(**row)

    def list_posts(self, voter_id: str) -> list[PostEntity]:
        with (
            get_connection() as connection,
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT posts.id,
                       posts.title,
                       posts.content,
                       posts.author,
                       posts.upvotes,
                       posts.downvotes,
                       posts.image_path,
                       votes.direction AS user_vote
                FROM posts
                         LEFT JOIN votes
                                   ON votes.post_id = posts.id AND votes.voter_id = %s
                ORDER BY posts.created_at DESC, posts.id DESC
                """,
                (voter_id,),
            )
            return [PostEntity(**row) for row in cursor.fetchall()]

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
                "SELECT id, title, content, author, upvotes, downvotes, image_path "
                "FROM posts WHERE id = %s",
                (post_id,),
            )
            row: dict[str, Any] | None = cursor.fetchone()
            if row is None:
                return None
            return PostEntity(**row)

    def upvote(self, post_id: int, voter_id: str) -> PostEntity | None:
        return self._register_vote(post_id, voter_id, "up", "upvotes")

    def downvote(self, post_id: int, voter_id: str) -> PostEntity | None:
        return self._register_vote(post_id, voter_id, "down", "downvotes")

    def _register_vote(
        self, post_id: int, voter_id: str, direction: str, column: str
    ) -> PostEntity | None:
        with (
            get_connection() as connection,
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT id FROM posts WHERE id = %s FOR UPDATE",
                (post_id,),
            )
            if cursor.fetchone() is None:
                return None

            cursor.execute(
                "SELECT direction FROM votes "
                "WHERE post_id = %s AND voter_id = %s FOR UPDATE",
                (post_id, voter_id),
            )
            existing: dict[str, Any] | None = cursor.fetchone()

            if existing is None:
                # No previous vote — register a new one.
                cursor.execute(
                    "INSERT INTO votes (post_id, voter_id, direction) "
                    "VALUES (%s, %s, %s)",
                    (post_id, voter_id, direction),
                )
                cursor.execute(
                    SQL(
                        "UPDATE posts SET {column} = {column} + 1 WHERE id = %s"
                    ).format(column=Identifier(column)),
                    (post_id,),
                )
            elif existing["direction"] == direction:
                # Same direction clicked again — remove the vote (toggle off).
                cursor.execute(
                    "DELETE FROM votes WHERE post_id = %s AND voter_id = %s",
                    (post_id, voter_id),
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
                cursor.execute(
                    "UPDATE votes SET direction = %s "
                    "WHERE post_id = %s AND voter_id = %s",
                    (direction, post_id, voter_id),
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
                       votes.direction AS user_vote
                FROM posts
                         LEFT JOIN votes
                                   ON votes.post_id = posts.id AND votes.voter_id = %s
                WHERE posts.id = %s
                """,
                (voter_id, post_id),
            )
            row: dict[str, Any] | None = cursor.fetchone()
            connection.commit()
            if row is None:
                return None
            return PostEntity(**row)

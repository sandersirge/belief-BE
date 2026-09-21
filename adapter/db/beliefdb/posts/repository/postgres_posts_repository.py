"""PostgreSQL-backed implementation of the `PostsRepository` port.

Uses the shared `get_connection()` helper and plain parameterized SQL — no
ORM, matching this project's preference for staying minimal until an ORM is
actually needed.
"""

from psycopg.rows import dict_row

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


class PostgresPostsRepository(PostsRepository):
    """Stores posts in a PostgreSQL `posts` table."""

    def ensure_schema(self) -> None:
        """Create the `posts` table if it doesn't already exist.

        Safe to call on every application startup; intentionally a plain
        `CREATE TABLE IF NOT EXISTS` rather than a migration tool, matching
        this project's current scale and stated preference for simplicity.
        """
        with get_connection() as connection, connection.cursor() as cursor:
            cursor.execute(_CREATE_TABLE_SQL)
            cursor.execute(
                "ALTER TABLE posts ADD COLUMN IF NOT EXISTS title TEXT NOT NULL DEFAULT ''"
            )
            cursor.execute("ALTER TABLE posts ADD COLUMN IF NOT EXISTS image_path TEXT")
            connection.commit()

    def create_post(
        self, title: str, content: str, author: str, image_path: str | None = None
    ) -> PostEntity:
        """Persist a new post and return it.

        Args:
            content: The text content of the post.
            author: The already-resolved display name.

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
                VALUES (%s, %s, %s, %s) RETURNING id, title, content, author, upvotes, downvotes, image_path
                """,
                (title, content, author, image_path),
            )
            row = cursor.fetchone()
            connection.commit()
            assert row is not None
            return PostEntity(**row)

    def list_posts(self) -> list[PostEntity]:
        """Return all posts, newest first.

        Returns:
            list[PostEntity]: All posts, most recently created first.
        """
        with (
            get_connection() as connection,
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT id, title, content, author, upvotes, downvotes, image_path
                FROM posts
                ORDER BY created_at DESC, id DESC
                """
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
                "SELECT id, title, content, author, upvotes, downvotes, image_path FROM posts WHERE id = %s",
                (post_id,),
            )
            row = cursor.fetchone()
            return PostEntity(**row) if row is not None else None

    def upvote(self, post_id: int) -> PostEntity | None:
        """Increment a post's upvote count and return the updated post.

        Args:
            post_id: The id of the post to upvote.

        Returns:
            PostEntity | None: The updated post, or None if no post has that id.
        """
        return self._increment_vote(post_id, "upvotes")

    def downvote(self, post_id: int) -> PostEntity | None:
        """Increment a post's downvote count and return the updated post.

        Args:
            post_id: The id of the post to downvote.

        Returns:
            PostEntity | None: The updated post, or None if no post has that id.
        """
        return self._increment_vote(post_id, "downvotes")

    def _increment_vote(self, post_id: int, column: str) -> PostEntity | None:
        """Increment `column` (either "upvotes" or "downvotes") for a post.

        Args:
            post_id: The id of the post to update.
            column: The vote column to increment; only ever called with a
                fixed, trusted literal, never user input.

        Returns:
            PostEntity | None: The updated post, or None if no post has that id.
        """
        with (
            get_connection() as connection,
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                f"""
                UPDATE posts
                SET {column} = {column} + 1
                WHERE id = %s
                RETURNING id, title, content, author, upvotes, downvotes, image_path
                """,
                (post_id,),
            )
            row = cursor.fetchone()
            connection.commit()
            return PostEntity(**row) if row is not None else None

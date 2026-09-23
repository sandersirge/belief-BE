"""The `PostsRepository` port: the storage contract usecases depend on.

Following this project's hexagonal architecture, this layer only declares
*what* storage operations exist for the `posts` table entity, never *how*
they are implemented. Concrete adapters (an in-memory store, a
PostgreSQL-backed store, etc.) implement this `Protocol` and live in
`adapter.db.belief.posts`; usecases in `core.belief.posts` are constructed
with one of them and never import an adapter directly.
"""

from typing import Protocol

from adapter.db.beliefdb.posts.entity.post_entity import PostEntity


class PostsRepository(Protocol):
    """Storage operations for the `posts` table entity."""

    def create_post(
        self, title: str, content: str, author: str, image_path: str | None = None
    ) -> PostEntity:
        """Persist a new post and return it.

        Args:
            title: The title of the post.
            content: The text content of the post.
            author: The already-resolved display name (business rules such as
                defaulting blank authors to "anonymous" are applied by the
                `CreatePostUsecase`, not the repository).
            image_path: Relative path of the uploaded image, if any.

        Returns:
            PostEntity: The newly created post, including its assigned id.
        """
        ...

    def list_posts(self) -> list[PostEntity]:
        """Return all posts, newest first.

        Returns:
            list[PostEntity]: All posts, most recently created first.
        """
        ...

    def get(self, post_id: int) -> PostEntity | None:
        """Look up a post by id.

        Args:
            post_id: The id of the post to find.

        Returns:
            PostEntity | None: The matching post, or None if no post has that id.
        """
        ...

    def upvote(self, post_id: int) -> PostEntity | None:
        """Increment a post's upvote count and return the updated post.

        Args:
            post_id: The id of the post to upvote.

        Returns:
            PostEntity | None: The updated post, or None if no post has that id.
        """
        ...

    def downvote(self, post_id: int) -> PostEntity | None:
        """Increment a post's downvote count and return the updated post.

        Args:
            post_id: The id of the post to downvote.

        Returns:
            PostEntity | None: The updated post, or None if no post has that id.
        """
        ...

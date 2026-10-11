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
            author: The already-resolved display name (business rules such as
                defaulting blank authors to "anonymous" are applied by the
                `CreatePostUsecase`, not the repository).
            image_path: Relative path of the uploaded image, if any.

        Returns:
            PostEntity: The newly created post, including its assigned id.
        """
        ...

    def list_posts(self, voter_id: str) -> list[PostEntity]:
        """Return all posts, newest first, annotated with `voter_id`'s vote.

        Args:
            voter_id: Opaque identifier of the current voter, used to determine
                each post's `user_vote`.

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

    def get_for_viewer(self, post_id: int, viewer_id: int | None) -> PostEntity | None:
        """Look up a post only when it is visible to the viewer."""
        ...

    def upvote(self, post_id: int, voter_id: str) -> PostEntity | None:
        """Register an upvote from `voter_id` and return the updated post.

        Voting is a per-voter toggle: if `voter_id` already upvoted this
        post, the vote is removed (toggle-off); if `voter_id` already
        downvoted this post, the vote is switched to an upvote.

        Args:
            post_id: The id of the post to upvote.
            voter_id: Opaque identifier of the voter, used to track and
                toggle/switch that voter's own vote on this post.

        Returns:
            PostEntity | None: The updated post, or None if no post has that id.
        """
        ...

    def downvote(self, post_id: int, voter_id: str) -> PostEntity | None:
        """Register a downvote from `voter_id` and return the updated post.

        Voting is a per-voter toggle: if `voter_id` already downvoted this
        post, the vote is removed (toggle-off); if `voter_id` already
        upvoted this post, the vote is switched to a downvote.

        Args:
            post_id: The id of the post to downvote.
            voter_id: Opaque identifier of the voter, used to track and
                toggle/switch that voter's own vote on this post.

        Returns:
            PostEntity | None: The updated post, or None if no post has that id.
        """
        ...

    def set_privacy(
        self, post_id: int, owner_id: int, is_private: bool
    ) -> PostEntity | None:
        """Set a post's privacy when it belongs to the caller."""
        ...

    def can_view_image(self, image_path: str, viewer_id: int | None) -> bool:
        """Check whether this viewer may access an uploaded post image."""
        ...

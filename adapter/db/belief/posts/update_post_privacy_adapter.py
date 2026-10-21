"""Narrow storage adapter for changing post visibility.

AI assistance: developed by Georg Lumila and Ralf Andreas Vendel with GitHub
Copilot (auto mode, GPT-6) assisting, then reviewed and tested by the team. See
README.md#ai-usage.
"""

from adapter.db.beliefdb.posts.entity.post_entity import PostEntity
from adapter.db.beliefdb.posts.repository.posts_repository import PostsRepository


class UpdatePostPrivacyAdapter:
    """Delegate the ownership-guarded update and missing-post lookup."""

    def __init__(self, repository: PostsRepository) -> None:
        self._repository = repository

    def set_privacy(
        self, post_id: int, owner_id: int, is_private: bool
    ) -> PostEntity | None:
        return self._repository.set_privacy(post_id, owner_id, is_private)

    def get(self, post_id: int) -> PostEntity | None:
        return self._repository.get(post_id)

    def get_for_viewer(self, post_id: int, viewer_id: int | None) -> PostEntity | None:
        """Look up a post only if it is visible to the viewer.

        Args:
            post_id: The id of the post to find.
            viewer_id: The authenticated caller's account id, if any.

        Returns:
            PostEntity | None: The post, or None if it is missing or private to
                someone else.
        """
        return self._repository.get_for_viewer(post_id, viewer_id)

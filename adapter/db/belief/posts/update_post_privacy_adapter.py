"""Narrow storage adapter for changing post visibility."""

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

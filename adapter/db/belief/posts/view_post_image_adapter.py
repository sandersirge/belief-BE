"""Narrow storage adapter for post-image visibility authorization."""

from adapter.db.beliefdb.posts.repository.posts_repository import PostsRepository


class ViewPostImageAdapter:
    """Check visibility without exposing post ownership to visitors."""

    def __init__(self, repository: PostsRepository) -> None:
        self._repository = repository

    def can_view_image(self, image_path: str, viewer_id: int | None) -> bool:
        return self._repository.can_view_image(image_path, viewer_id)

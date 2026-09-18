"""Usecase-specific adapter for listing posts.

Thin wrapper around `PostsRepository.list_posts`, giving `ListPostsUsecase`
a narrow dependency instead of the full repository interface.
"""

from adapter.db.beliefdb.posts.entity.post_entity import PostEntity
from adapter.db.beliefdb.posts.repository.posts_repository import PostsRepository


class ListPostsAdapter:
    """Calls `PostsRepository.list_posts` on behalf of `ListPostsUsecase`."""

    def __init__(self, repository: PostsRepository) -> None:
        """Initialize the adapter with the repository it delegates to.

        Args:
            repository: Storage implementation satisfying `PostsRepository`.
        """
        self._repository = repository

    def list_posts(self) -> list[PostEntity]:
        """Return all posts, newest first.

        Returns:
            list[PostEntity]: All posts, most recently created first.
        """
        return self._repository.list_posts()

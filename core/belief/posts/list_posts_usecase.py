"""Usecase: list all posts."""

from adapter.db.belief.posts.list_posts_adapter import ListPostsAdapter
from adapter.db.beliefdb.posts.entity.post_entity import PostEntity


class ListPostsUsecase:
    """Returns all posts, newest first."""

    def __init__(self, adapter: ListPostsAdapter) -> None:
        """Initialize the usecase with the adapter it reads posts from.

        Args:
            adapter: Usecase-specific adapter calling `PostsRepository.list_posts`.
        """
        self._adapter = adapter

    def execute(self) -> list[PostEntity]:
        """Return all posts, newest first.

        Returns:
            list[PostEntity]: All posts, most recently created first.
        """
        return self._adapter.list_posts()

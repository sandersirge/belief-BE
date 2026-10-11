"""Usecase-specific adapter for creating a post.

Thin wrapper around `PostsRepository.create_post`, giving
`CreatePostUsecase` a narrow dependency instead of the full repository
interface.
"""

from adapter.db.beliefdb.posts.entity.post_entity import PostEntity
from adapter.db.beliefdb.posts.repository.posts_repository import PostsRepository


class CreatePostAdapter:
    """Calls `PostsRepository.create_post` on behalf of `CreatePostUsecase`."""

    def __init__(self, repository: PostsRepository) -> None:
        """Initialize the adapter with the repository it delegates to.

        Args:
            repository: Storage implementation satisfying `PostsRepository`.
        """
        self._repository = repository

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
            image_path: Relative path of the saved image, if one was uploaded.

        Returns:
            PostEntity: The newly created post, including its assigned id.
        """
        return self._repository.create_post(
            title=title,
            content=content,
            author=author,
            image_path=image_path,
            owner_id=owner_id,
            is_anonymous=is_anonymous,
        )

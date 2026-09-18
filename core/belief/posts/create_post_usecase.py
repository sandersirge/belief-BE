"""Usecase: create a new post."""

from dataclasses import dataclass

from adapter.db.belief.posts.create_post_adapter import CreatePostAdapter
from adapter.db.beliefdb.posts.entity.post_entity import PostEntity


class CreatePostUsecase:
    """Creates a new post, applying the anonymous-author business rule."""

    @dataclass
    class RequestDto:
        """Input for creating a post."""

        content: str
        author: str | None = None

    def __init__(self, adapter: CreatePostAdapter) -> None:
        """Initialize the usecase with the adapter it stores posts through.

        Args:
            adapter: Usecase-specific adapter calling `PostsRepository.create_post`.
        """
        self._adapter = adapter

    def execute(self, request: "CreatePostUsecase.RequestDto") -> PostEntity:
        """Create a new post.

        Args:
            request: The content and optional author of the new post. A
                blank or missing author defaults to "anonymous".

        Returns:
            PostEntity: The newly created post.
        """
        resolved_author = (request.author or "").strip() or "anonymous"
        return self._adapter.create_post(request.content, resolved_author)

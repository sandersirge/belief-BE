"""Usecase: create a new post.

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team, those by Ralf
Andreas Vendel made with GitHub Copilot (auto mode, GPT-6) assisting. See
README.md#ai-usage.
"""

from __future__ import annotations

from dataclasses import dataclass

from adapter.db.belief.posts.create_post_adapter import CreatePostAdapter
from adapter.db.beliefdb.posts.entity.post_entity import PostEntity


class CreatePostUsecase:
    """Creates a new post, applying the anonymous-author business rule."""

    @dataclass
    class RequestDto:
        """Input for creating a post."""

        title: str
        content: str
        author: str | None = None
        image_path: str | None = None
        owner_id: int | None = None
        is_anonymous: bool = False

    def __init__(self, adapter: CreatePostAdapter) -> None:
        """Initialize the usecase with the adapter it stores posts through.

        Args:
            adapter: Usecase-specific adapter calling `PostsRepository.create_post`.
        """
        self._adapter = adapter

    def execute(self, request: CreatePostUsecase.RequestDto) -> PostEntity:
        """Create a new post.

        Args:
            request: The content and optional author of the new post. A
                blank or missing author defaults to "anonymous".

        Returns:
            PostEntity: The newly created post.
        """
        resolved_author = (request.author or "").strip() or "anonymous"
        if request.is_anonymous:
            resolved_author = "anonymous"
        return self._adapter.create_post(
            title=request.title,
            content=request.content,
            author=resolved_author,
            image_path=request.image_path,
            owner_id=request.owner_id,
            is_anonymous=request.is_anonymous,
        )

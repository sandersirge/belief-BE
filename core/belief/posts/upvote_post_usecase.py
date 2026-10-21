"""Usecase: upvote a post.

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team, those by Georg
Lumila made with GitHub Copilot (auto mode, GPT-6) assisting. See
README.md#ai-usage.
"""

from __future__ import annotations

from dataclasses import dataclass

from adapter.db.belief.posts.upvote_post_adapter import UpvotePostAdapter
from adapter.db.beliefdb.posts.entity.post_entity import PostEntity


class UpvotePostUsecase:
    """Increments a post's upvote count."""

    @dataclass
    class RequestDto:
        """Input for upvoting a post."""

        post_id: int
        voter_id: str

    def __init__(self, adapter: UpvotePostAdapter) -> None:
        """Initialize the usecase with the adapter it updates posts through.

        Args:
            adapter: Usecase-specific adapter calling `PostsRepository.upvote`.
        """
        self._adapter = adapter

    def execute(self, request: UpvotePostUsecase.RequestDto) -> PostEntity | None:
        """Increment a post's upvote count.

        Args:
            request: Identifies which post to upvote.

        Returns:
            PostEntity | None: The updated post, or None if no post has that id.
        """
        return self._adapter.upvote(request.post_id, request.voter_id)

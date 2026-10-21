"""Usecase: downvote a post.

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team, those by Georg
Lumila made with GitHub Copilot (auto mode, GPT-6) assisting. See
README.md#ai-usage.
"""

from __future__ import annotations

from dataclasses import dataclass

from adapter.db.belief.posts.downvote_post_adapter import DownvotePostAdapter
from adapter.db.beliefdb.posts.entity.post_entity import PostEntity


class DownvotePostUsecase:
    """Increments a post's downvote count."""

    @dataclass
    class RequestDto:
        """Input for downvoting a post."""

        post_id: int
        voter_id: str

    def __init__(self, adapter: DownvotePostAdapter) -> None:
        """Initialize the usecase with the adapter it updates posts through.

        Args:
            adapter: Usecase-specific adapter calling `PostsRepository.downvote`.
        """
        self._adapter = adapter

    def execute(self, request: DownvotePostUsecase.RequestDto) -> PostEntity | None:
        """Increment a post's downvote count.

        Args:
            request: Identifies which post to downvote.

        Returns:
            PostEntity | None: The updated post, or None if no post has that id.
        """
        return self._adapter.downvote(request.post_id, request.voter_id)

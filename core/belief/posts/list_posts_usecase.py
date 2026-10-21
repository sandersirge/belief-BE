"""Usecase: list all posts.

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team, those by Georg
Lumila made with GitHub Copilot (auto mode, GPT-6) assisting. See
README.md#ai-usage.
"""

from __future__ import annotations

from dataclasses import dataclass

from adapter.db.belief.posts.list_posts_adapter import ListPostsAdapter
from adapter.db.beliefdb.posts.entity.post_entity import PostEntity


class ListPostsUsecase:
    """Returns all posts, newest first, annotated with the caller's vote."""

    @dataclass
    class RequestDto:
        """Input for listing posts."""

        voter_id: str

    def __init__(self, adapter: ListPostsAdapter) -> None:
        """Initialize the usecase with the adapter it reads posts from.

        Args:
            adapter: Usecase-specific adapter calling `PostsRepository.list_posts`.
        """
        self._adapter = adapter

    def execute(self, request: ListPostsUsecase.RequestDto) -> list[PostEntity]:
        """Return all posts, newest first, annotated with `voter_id`'s vote.

        Args:
            request: Identifies the current voter, so each post can be
                annotated with their vote.

        Returns:
            list[PostEntity]: All posts, most recently created first.
        """
        return self._adapter.list_posts(request.voter_id)

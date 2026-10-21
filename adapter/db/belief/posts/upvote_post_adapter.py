"""Usecase-specific adapter for upvoting a post.

Thin wrapper around `PostsRepository.upvote`, giving `UpvotePostUsecase` a
narrow dependency instead of the full repository interface.

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team, those by Georg
Lumila made with GitHub Copilot (auto mode, GPT-6) assisting. See
README.md#ai-usage.
"""

from adapter.db.beliefdb.posts.entity.post_entity import PostEntity
from adapter.db.beliefdb.posts.repository.posts_repository import PostsRepository


class UpvotePostAdapter:
    """Calls `PostsRepository.upvote` on behalf of `UpvotePostUsecase`."""

    def __init__(self, repository: PostsRepository) -> None:
        """Initialize the adapter with the repository it delegates to.

        Args:
            repository: The shared `PostsRepository` it delegates to.
        """
        self._repository = repository

    def upvote(self, post_id: int, voter_id: str) -> PostEntity | None:
        """Register an upvote from `voter_id` and return the updated post.

        Args:
            post_id: The id of the post to upvote.
            voter_id: Opaque identifier of the voter.

        Returns:
            PostEntity | None: The updated post, or None if no post has that id.
        """
        return self._repository.upvote(post_id, voter_id)

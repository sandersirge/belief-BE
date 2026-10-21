"""Usecase-specific adapter for downvoting a post.

Thin wrapper around `PostsRepository.downvote`, giving `DownvotePostUsecase`
a narrow dependency instead of the full repository interface.

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team, those by Georg
Lumila made with GitHub Copilot (auto mode, GPT-6) assisting. See
README.md#ai-usage.
"""

from adapter.db.beliefdb.posts.entity.post_entity import PostEntity
from adapter.db.beliefdb.posts.repository.posts_repository import PostsRepository


class DownvotePostAdapter:
    """Calls `PostsRepository.downvote` on behalf of `DownvotePostUsecase`."""

    def __init__(self, repository: PostsRepository) -> None:
        """Initialize the adapter with the repository it delegates to.

        Args:
            repository: The shared `PostsRepository` it delegates to.
        """
        self._repository = repository

    def downvote(self, post_id: int, voter_id: str) -> PostEntity | None:
        """Register a downvote from `voter_id` and return the updated post.

        Args:
            post_id: The id of the post to downvote.
            voter_id: Opaque identifier of the voter.

        Returns:
            PostEntity | None: The updated post, or None if no post has that id.
        """
        return self._repository.downvote(post_id, voter_id)

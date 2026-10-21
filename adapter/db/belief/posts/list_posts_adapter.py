"""Usecase-specific adapter for listing posts.

Thin wrapper around `PostsRepository.list_posts`, giving `ListPostsUsecase`
a narrow dependency instead of the full repository interface.

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team, those by Georg
Lumila made with GitHub Copilot (auto mode, GPT-6) assisting. See
README.md#ai-usage.
"""

from adapter.db.beliefdb.posts.entity.post_entity import PostEntity
from adapter.db.beliefdb.posts.repository.posts_repository import PostsRepository


class ListPostsAdapter:
    """Calls `PostsRepository.list_posts` on behalf of `ListPostsUsecase`."""

    def __init__(self, repository: PostsRepository) -> None:
        """Initialize the adapter with the repository it delegates to.

        Args:
            repository: The shared `PostsRepository` it delegates to.
        """
        self._repository = repository

    def list_posts(self, voter_id: str) -> list[PostEntity]:
        """Return all posts, newest first, annotated with `voter_id`'s vote.

        Args:
            voter_id: Opaque identifier of the current voter.

        Returns:
            list[PostEntity]: All posts, most recently created first.
        """
        return self._repository.list_posts(voter_id)

"""Usecase-specific adapter for listing posts.

Thin wrapper around `PostsRepository.list_posts`, giving `ListPostsUsecase`
a narrow dependency instead of the full repository interface.

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team, those by Georg
Lumila made with GitHub Copilot (auto mode, GPT-6) assisting; paging added by
Sander Sirge with Claude Code (Claude Opus 5.5, Dec 2026). See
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

    def list_posts(
        self, voter_id: str, limit: int, before: int | None
    ) -> list[PostEntity]:
        """Return one page of posts, newest first, with `voter_id`'s vote.

        Args:
            voter_id: Opaque identifier of the current voter.
            limit: The most posts to return.
            before: Return only posts with a lower id; None for the newest.

        Returns:
            list[PostEntity]: Up to `limit` posts, highest id (newest) first.
        """
        return self._repository.list_posts(voter_id, limit, before)

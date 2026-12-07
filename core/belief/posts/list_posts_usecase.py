"""Usecase: list posts one page at a time.

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team, those by Georg
Lumila made with GitHub Copilot (auto mode, GPT-6) assisting; keyset paging
added by Sander Sirge with Claude Code (Claude Opus 5.5, Dec 2026). See
README.md#ai-usage.
"""

from __future__ import annotations

from dataclasses import dataclass

from adapter.db.belief.posts.list_posts_adapter import ListPostsAdapter
from adapter.db.beliefdb.posts.entity.post_entity import PostEntity

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


class ListPostsUsecase:
    """Returns one page of posts, newest first, annotated with the caller's vote."""

    @dataclass
    class RequestDto:
        """Input for listing posts.

        `limit` is clamped to 1..`MAX_PAGE_SIZE`; `before` is the post id a
        previous page returned as its `next_cursor`, or None for the newest.
        """

        voter_id: str
        limit: int = DEFAULT_PAGE_SIZE
        before: int | None = None

    @dataclass
    class ResponseDto:
        """One page of posts and where the next page starts.

        `next_cursor` is the id of the page's last post, or None on the last
        page.
        """

        posts: list[PostEntity]
        next_cursor: int | None

    def __init__(self, adapter: ListPostsAdapter) -> None:
        """Initialize the usecase with the adapter it reads posts from.

        Args:
            adapter: Usecase-specific adapter calling `PostsRepository.list_posts`.
        """
        self._adapter = adapter

    def execute(
        self, request: ListPostsUsecase.RequestDto
    ) -> ListPostsUsecase.ResponseDto:
        """Return a page of posts, newest first, annotated with `voter_id`'s vote.

        Asks the adapter for one post more than the page holds: if it comes
        back, there is a next page, and it starts after the page's last post.

        Args:
            request: Identifies the current voter, so each post can be
                annotated with their vote, and which page to read.

        Returns:
            ListPostsUsecase.ResponseDto: Up to `limit` posts, highest id
                (newest) first, and the cursor of the next page.
        """
        limit = min(max(request.limit, 1), MAX_PAGE_SIZE)
        rows = self._adapter.list_posts(request.voter_id, limit + 1, request.before)
        posts = rows[:limit]
        next_cursor = posts[-1].id if len(rows) > limit else None
        return ListPostsUsecase.ResponseDto(posts=posts, next_cursor=next_cursor)

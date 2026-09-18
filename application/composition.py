"""Composition root helpers for building usecases with real adapters.

Kept separate from `belief_application.py` so both the FastAPI app and tests
can build the same wiring without importing FastAPI-specific request-handling
code, and to avoid a circular import between the app-assembly module (which
registers controllers) and the controllers (which need these providers for
`Depends(...)`).
"""

from functools import lru_cache

from adapter.db.belief.posts.create_post_adapter import CreatePostAdapter
from adapter.db.belief.posts.downvote_post_adapter import DownvotePostAdapter
from adapter.db.belief.posts.list_posts_adapter import ListPostsAdapter
from adapter.db.belief.posts.upvote_post_adapter import UpvotePostAdapter
from adapter.db.beliefdb.posts.repository.postgres_posts_repository import (
    PostgresPostsRepository,
)
from core.belief.posts.create_post_usecase import CreatePostUsecase
from core.belief.posts.downvote_post_usecase import DownvotePostUsecase
from core.belief.posts.list_posts_usecase import ListPostsUsecase
from core.belief.posts.upvote_post_usecase import UpvotePostUsecase


@lru_cache
def get_posts_repository() -> PostgresPostsRepository:
    """Return the process-wide `PostgresPostsRepository` instance.

    Cached so every call (including each request's `Depends`) shares the same
    repository instance rather than constructing a new one per request.

    Returns:
        PostgresPostsRepository: The shared repository instance.
    """
    return PostgresPostsRepository()


def get_create_post_usecase() -> CreatePostUsecase:
    """Build a `CreatePostUsecase` wired to the real PostgreSQL repository.

    Returns:
        CreatePostUsecase: A usecase backed by `CreatePostAdapter`, which in
        turn delegates to `PostgresPostsRepository`.
    """
    return CreatePostUsecase(CreatePostAdapter(get_posts_repository()))


def get_list_posts_usecase() -> ListPostsUsecase:
    """Build a `ListPostsUsecase` wired to the real PostgreSQL repository.

    Returns:
        ListPostsUsecase: A usecase backed by `ListPostsAdapter`, which in
        turn delegates to `PostgresPostsRepository`.
    """
    return ListPostsUsecase(ListPostsAdapter(get_posts_repository()))


def get_upvote_post_usecase() -> UpvotePostUsecase:
    """Build an `UpvotePostUsecase` wired to the real PostgreSQL repository.

    Returns:
        UpvotePostUsecase: A usecase backed by `UpvotePostAdapter`, which in
        turn delegates to `PostgresPostsRepository`.
    """
    return UpvotePostUsecase(UpvotePostAdapter(get_posts_repository()))


def get_downvote_post_usecase() -> DownvotePostUsecase:
    """Build a `DownvotePostUsecase` wired to the real PostgreSQL repository.

    Returns:
        DownvotePostUsecase: A usecase backed by `DownvotePostAdapter`, which
        in turn delegates to `PostgresPostsRepository`.
    """
    return DownvotePostUsecase(DownvotePostAdapter(get_posts_repository()))

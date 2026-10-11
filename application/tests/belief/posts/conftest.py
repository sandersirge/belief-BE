"""Shared fixtures for the posts HTTP integration tests.

These tests exercise FastAPI's routing and dependency wiring end-to-end, but
use an in-memory repository instead of a real PostgreSQL database, so this
tier stays fast and independent of any running database. Real-database
checks for `PostgresPostsRepository` live in
`application/tests/beliefdb/posts/test_postgres_posts_repository.py` (see
`docs/dev.md` for how to run them locally).
"""

from collections.abc import Callable, Iterator

import pytest

from adapter.db.belief.posts.create_post_adapter import CreatePostAdapter
from adapter.db.belief.posts.downvote_post_adapter import DownvotePostAdapter
from adapter.db.belief.posts.list_posts_adapter import ListPostsAdapter
from adapter.db.belief.posts.update_post_privacy_adapter import UpdatePostPrivacyAdapter
from adapter.db.belief.posts.upvote_post_adapter import UpvotePostAdapter
from adapter.db.belief.posts.view_post_image_adapter import ViewPostImageAdapter
from adapter.db.beliefdb.auth.repository.in_memory_auth_repository import (
    InMemoryAuthRepository,
)
from adapter.db.beliefdb.posts.repository.in_memory_posts_repository import (
    InMemoryPostsRepository,
)
from application.belief_application import app
from application.composition import (
    get_auth_repository,
    get_create_post_usecase,
    get_downvote_post_usecase,
    get_list_posts_usecase,
    get_posts_repository,
    get_update_post_privacy_usecase,
    get_upvote_post_usecase,
    get_view_post_image_usecase,
)
from core.belief.posts.create_post_usecase import CreatePostUsecase
from core.belief.posts.downvote_post_usecase import DownvotePostUsecase
from core.belief.posts.list_posts_usecase import ListPostsUsecase
from core.belief.posts.update_post_privacy_usecase import UpdatePostPrivacyUsecase
from core.belief.posts.upvote_post_usecase import UpvotePostUsecase
from core.belief.posts.view_post_image_usecase import ViewPostImageUsecase


@pytest.fixture(autouse=True)
def _fake_posts_usecases() -> Iterator[None]:
    """Give each test its own fresh, in-memory-backed set of posts usecases.

    Overrides the app's real (Postgres-backed) dependencies for the duration
    of the test, so no database connection is required and posts created by
    one test are never visible to another.
    """
    repository = InMemoryPostsRepository()
    auth_repository = InMemoryAuthRepository()
    overrides: dict[Callable[..., object], Callable[..., object]] = {
        get_auth_repository: lambda: auth_repository,
        get_posts_repository: lambda: repository,
        get_create_post_usecase: lambda: CreatePostUsecase(
            CreatePostAdapter(repository)
        ),
        get_list_posts_usecase: lambda: ListPostsUsecase(ListPostsAdapter(repository)),
        get_upvote_post_usecase: lambda: UpvotePostUsecase(
            UpvotePostAdapter(repository)
        ),
        get_downvote_post_usecase: lambda: DownvotePostUsecase(
            DownvotePostAdapter(repository)
        ),
        get_update_post_privacy_usecase: lambda: UpdatePostPrivacyUsecase(
            UpdatePostPrivacyAdapter(repository)
        ),
        get_view_post_image_usecase: lambda: ViewPostImageUsecase(
            ViewPostImageAdapter(repository)
        ),
    }
    app.dependency_overrides.update(overrides)
    yield
    for key in overrides:
        app.dependency_overrides.pop(key, None)

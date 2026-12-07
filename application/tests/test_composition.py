"""Unit tests for the composition root's usecase-wiring functions.

These call the real `get_*_usecase()` factories (not usecases built around
repository mocks), but only construct objects — they never touch a live
database, since `PostsRepository()` doesn't connect until a query actually
runs.

AI assistance: developed by Georg Lumila and Ralf Andreas Vendel with GitHub
Copilot (auto mode, GPT-6) assisting, then reviewed and tested by the team. See
README.md#ai-usage.
"""

import asyncio

from application.composition import (
    get_auth_repository,
    get_create_post_usecase,
    get_downvote_post_usecase,
    get_list_posts_usecase,
    get_posts_repository,
    get_readiness_check_usecase,
    get_update_post_privacy_usecase,
    get_upvote_post_usecase,
    get_view_post_image_usecase,
)
from core.belief.health.readiness_check_usecase import ReadinessCheckUsecase
from core.belief.posts.create_post_usecase import CreatePostUsecase
from core.belief.posts.downvote_post_usecase import DownvotePostUsecase
from core.belief.posts.list_posts_usecase import ListPostsUsecase
from core.belief.posts.update_post_privacy_usecase import UpdatePostPrivacyUsecase
from core.belief.posts.upvote_post_usecase import UpvotePostUsecase
from core.belief.posts.view_post_image_usecase import ViewPostImageUsecase


def test_get_posts_repository_returns_same_instance_when_cached():
    first = get_posts_repository()
    second = get_posts_repository()
    assert first is second


def test_get_create_post_usecase_returns_wired_usecase():
    usecase = get_create_post_usecase()
    assert isinstance(usecase, CreatePostUsecase)


def test_get_list_posts_usecase_returns_wired_usecase():
    usecase = get_list_posts_usecase()
    assert isinstance(usecase, ListPostsUsecase)


def test_get_upvote_post_usecase_returns_wired_usecase():
    usecase = get_upvote_post_usecase()
    assert isinstance(usecase, UpvotePostUsecase)


def test_get_downvote_post_usecase_returns_wired_usecase():
    usecase = get_downvote_post_usecase()
    assert isinstance(usecase, DownvotePostUsecase)


def test_get_auth_repository_is_cached():
    assert get_auth_repository() is get_auth_repository()


def test_get_visibility_usecases_return_wired_usecases():
    assert isinstance(get_update_post_privacy_usecase(), UpdatePostPrivacyUsecase)
    assert isinstance(get_view_post_image_usecase(), ViewPostImageUsecase)


def test_get_image_store_uses_upload_dir(monkeypatch, tmp_path):
    from adapter.storage.image_store import FileImageStore
    from application.composition import get_image_store

    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))

    store = get_image_store()

    assert isinstance(store, FileImageStore)
    store.save("posts/a.png", b"x")
    assert (tmp_path / "posts" / "a.png").read_bytes() == b"x"


def test_get_readiness_check_usecase_is_async_and_returns_wired_usecase():
    usecase = asyncio.run(get_readiness_check_usecase())
    assert isinstance(usecase, ReadinessCheckUsecase)

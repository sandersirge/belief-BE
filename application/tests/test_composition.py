"""Unit tests for the composition root's usecase-wiring functions.

These call the real `get_*_usecase()` factories (not usecases built with
`InMemoryPostsRepository`), but only construct objects — they never touch a
live database, since `PostgresPostsRepository()` doesn't connect until a
query actually runs.
"""

from application.composition import (
    get_create_post_usecase,
    get_downvote_post_usecase,
    get_list_posts_usecase,
    get_posts_repository,
    get_upvote_post_usecase,
)
from core.belief.posts.create_post_usecase import CreatePostUsecase
from core.belief.posts.downvote_post_usecase import DownvotePostUsecase
from core.belief.posts.list_posts_usecase import ListPostsUsecase
from core.belief.posts.upvote_post_usecase import UpvotePostUsecase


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

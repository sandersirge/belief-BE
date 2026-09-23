"""Unit tests for `InMemoryPostsRepository` storage behavior."""

from adapter.db.beliefdb.posts.repository.in_memory_posts_repository import (
    InMemoryPostsRepository,
)


def test_create_post_returns_post_with_assigned_id():
    repository = InMemoryPostsRepository()
    post = repository.create_post(title="Title", content="Hello world", author="Ralf")
    assert post.id == 1
    assert post.title == "Title"
    assert post.content == "Hello world"
    assert post.author == "Ralf"
    assert post.upvotes == 0
    assert post.downvotes == 0
    assert post.image_path is None


def test_list_posts_returns_newest_first():
    repository = InMemoryPostsRepository()
    repository.create_post(title="First title", content="First", author="anonymous")
    repository.create_post(title="Second title", content="Second", author="anonymous")
    posts = repository.list_posts()
    assert posts[0].content == "Second"
    assert posts[1].content == "First"


def test_get_returns_matching_post():
    repository = InMemoryPostsRepository()
    post = repository.create_post(title="Title", content="Hello", author="anonymous")
    assert repository.get(post.id) == post


def test_get_missing_post_returns_none():
    repository = InMemoryPostsRepository()
    assert repository.get(999) is None


def test_upvote_increments_upvotes():
    repository = InMemoryPostsRepository()
    post = repository.create_post(title="Title", content="Hello", author="anonymous")
    updated = repository.upvote(post.id)
    assert updated is not None
    assert updated.upvotes == 1


def test_upvote_missing_post_returns_none():
    repository = InMemoryPostsRepository()
    assert repository.upvote(999) is None


def test_downvote_increments_downvotes():
    repository = InMemoryPostsRepository()
    post = repository.create_post(title="Title", content="Hello", author="anonymous")
    updated = repository.downvote(post.id)
    assert updated is not None
    assert updated.downvotes == 1


def test_downvote_missing_post_returns_none():
    repository = InMemoryPostsRepository()
    assert repository.downvote(999) is None


def test_create_post_with_image_path():
    repository = InMemoryPostsRepository()
    post = repository.create_post(
        title="Title", content="Hello", author="Ralf", image_path="posts/abc.jpg"
    )
    assert post.image_path == "posts/abc.jpg"

from app.domain.posts.service import PostsService


def test_create_post_returns_post_with_defaults():
    service = PostsService()
    post = service.create_post("Hello world", "Ralf")
    assert post["content"] == "Hello world"
    assert post["author"] == "Ralf"
    assert post["upvotes"] == 0
    assert post["downvotes"] == 0


def test_create_post_returns_post_anonymous():
    service = PostsService()
    post = service.create_post("Hello", "")
    assert post["content"] == "Hello"
    assert post["author"] == "anonymous"
    assert post["upvotes"] == 0
    assert post["downvotes"] == 0


def test_list_posts_returns_newest_first():
    service = PostsService()
    service.create_post("First")
    service.create_post("Second")
    posts = service.list_posts()
    assert posts[0]["content"] == "Second"
    assert posts[1]["content"] == "First"


def test_upvote_increments_upvotes():
    service = PostsService()
    post = service.create_post("Hello")
    updated = service.upvote(post["id"])
    assert updated["upvotes"] == 1


def test_upvote_missing_post_returns_none():
    service = PostsService()
    result = service.upvote(999)
    assert result is None


def test_downvote_increments_downvotes():
    service = PostsService()
    post = service.create_post("Hello")
    updated = service.downvote(post["id"])
    assert updated["downvotes"] == 1


def test_downvote_missing_post_returns_none():
    service = PostsService()
    result = service.downvote(999)
    assert result is None

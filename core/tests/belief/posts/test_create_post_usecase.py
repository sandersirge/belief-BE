from adapter.db.belief.posts.create_post_adapter import CreatePostAdapter
from adapter.db.beliefdb.posts.repository.in_memory_posts_repository import (
    InMemoryPostsRepository,
)
from core.belief.posts.create_post_usecase import CreatePostUsecase


def _make_usecase() -> CreatePostUsecase:
    return CreatePostUsecase(CreatePostAdapter(InMemoryPostsRepository()))


def test_create_post_returns_post_with_defaults():
    usecase = _make_usecase()
    post = usecase.execute(
        CreatePostUsecase.RequestDto(content="Hello world", author="Ralf")
    )
    assert post.content == "Hello world"
    assert post.author == "Ralf"
    assert post.upvotes == 0
    assert post.downvotes == 0


def test_create_post_returns_post_anonymous():
    usecase = _make_usecase()
    post = usecase.execute(CreatePostUsecase.RequestDto(content="Hello", author=""))
    assert post.content == "Hello"
    assert post.author == "anonymous"
    assert post.upvotes == 0
    assert post.downvotes == 0

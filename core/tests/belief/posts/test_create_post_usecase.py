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
        CreatePostUsecase.RequestDto(
            title="Title", content="Hello world", author="Ralf"
        )
    )
    assert post.title == "Title"
    assert post.content == "Hello world"
    assert post.author == "Ralf"
    assert post.upvotes == 0
    assert post.downvotes == 0


def test_create_post_returns_post_anonymous():
    usecase = _make_usecase()
    post = usecase.execute(
        CreatePostUsecase.RequestDto(title="Title", content="Hello", author="")
    )
    assert post.title == "Title"
    assert post.content == "Hello"
    assert post.author == "anonymous"
    assert post.upvotes == 0
    assert post.downvotes == 0


def test_create_post_with_image_path():
    usecase = _make_usecase()
    post = usecase.execute(
        CreatePostUsecase.RequestDto(
            title="Title", content="Hello", author="Ralf", image_path="posts/abc.jpg"
        )
    )
    assert post.image_path == "posts/abc.jpg"


def test_create_post_without_image_path_defaults_to_none():
    usecase = _make_usecase()
    post = usecase.execute(
        CreatePostUsecase.RequestDto(title="Title", content="Hello", author="Ralf")
    )
    assert post.image_path is None


def test_explicit_anonymous_creation_hides_author_but_retains_owner():
    post = _make_usecase().execute(
        CreatePostUsecase.RequestDto(
            title="Title", content="Hello", author="Ada", owner_id=1, is_anonymous=True
        )
    )
    assert post.author == "anonymous"
    assert post.owner_id == 1
    assert post.is_anonymous

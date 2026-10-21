# AI assistance: developed by the team: Sander Sirge's changes made with Claude
# (Anthropic) and those by Ralf Andreas Vendel with GitHub Copilot (auto mode, GPT-6)
# assisting, then reviewed and tested by the team. See README.md#ai-usage.
#
from unittest.mock import MagicMock

from adapter.db.belief.posts.create_post_adapter import CreatePostAdapter
from adapter.db.beliefdb.posts.entity.post_entity import PostEntity
from core.belief.posts.create_post_usecase import CreatePostUsecase
from testsupport.repositories import MakePost


def _execute(
    posts_repository: MagicMock, request: CreatePostUsecase.RequestDto
) -> PostEntity:
    return CreatePostUsecase(CreatePostAdapter(posts_repository)).execute(request)


def test_create_post_stores_resolved_fields_and_returns_the_stored_post(
    posts_repository: MagicMock, make_post: MakePost
):
    stored = make_post(author="Ralf", content="Hello world")
    posts_repository.create_post.return_value = stored

    post = _execute(
        posts_repository,
        CreatePostUsecase.RequestDto(
            title="Title", content="Hello world", author="Ralf"
        ),
    )

    assert post is stored
    posts_repository.create_post.assert_called_once_with(
        title="Title",
        content="Hello world",
        author="Ralf",
        image_path=None,
        owner_id=None,
        is_anonymous=False,
    )


def test_create_post_defaults_a_blank_author_to_anonymous(
    posts_repository: MagicMock, make_post: MakePost
):
    posts_repository.create_post.return_value = make_post(author="anonymous")

    _execute(
        posts_repository,
        CreatePostUsecase.RequestDto(title="Title", content="Hello", author="  "),
    )

    assert posts_repository.create_post.call_args.kwargs["author"] == "anonymous"


def test_create_post_passes_the_image_path_through(
    posts_repository: MagicMock, make_post: MakePost
):
    posts_repository.create_post.return_value = make_post(image_path="posts/abc.jpg")

    _execute(
        posts_repository,
        CreatePostUsecase.RequestDto(
            title="Title", content="Hello", author="Ralf", image_path="posts/abc.jpg"
        ),
    )

    kwargs = posts_repository.create_post.call_args.kwargs
    assert kwargs["image_path"] == "posts/abc.jpg"


def test_explicit_anonymous_creation_hides_author_but_retains_owner(
    posts_repository: MagicMock, make_post: MakePost
):
    posts_repository.create_post.return_value = make_post(
        author="anonymous", owner_id=1, is_anonymous=True
    )

    _execute(
        posts_repository,
        CreatePostUsecase.RequestDto(
            title="Title", content="Hello", author="Ada", owner_id=1, is_anonymous=True
        ),
    )

    kwargs = posts_repository.create_post.call_args.kwargs
    assert (kwargs["author"], kwargs["owner_id"], kwargs["is_anonymous"]) == (
        "anonymous",
        1,
        True,
    )

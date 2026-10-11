"""Unit tests for ownership/privacy and image-visibility orchestration."""

import pytest

from adapter.db.belief.posts.update_post_privacy_adapter import UpdatePostPrivacyAdapter
from adapter.db.belief.posts.view_post_image_adapter import ViewPostImageAdapter
from adapter.db.beliefdb.posts.repository.in_memory_posts_repository import (
    InMemoryPostsRepository,
)
from core.belief.posts.update_post_privacy_usecase import (
    PostNotFoundError,
    PostOwnershipRequiredError,
    UpdatePostPrivacyUsecase,
)
from core.belief.posts.view_post_image_usecase import ViewPostImageUsecase


def test_owner_can_make_post_private_and_public_without_losing_votes() -> None:
    repository = InMemoryPostsRepository()
    post = repository.create_post("Title", "Body", "Ada", owner_id=1)
    repository.upvote(post.id, "2")
    usecase = UpdatePostPrivacyUsecase(UpdatePostPrivacyAdapter(repository))
    for is_private in [True, False]:
        result = usecase.execute(
            UpdatePostPrivacyUsecase.RequestDto(post.id, 1, is_private)
        )
        assert result.is_private is is_private
        assert result.owner_id == 1
        assert result.upvotes == 1


def test_privacy_distinguishes_missing_posts_from_unauthorized_owners() -> None:
    repository = InMemoryPostsRepository()
    post = repository.create_post("Title", "Body", "Ada", owner_id=1)
    usecase = UpdatePostPrivacyUsecase(UpdatePostPrivacyAdapter(repository))
    with pytest.raises(PostNotFoundError):
        usecase.execute(UpdatePostPrivacyUsecase.RequestDto(999, 1, True))
    with pytest.raises(PostOwnershipRequiredError):
        usecase.execute(UpdatePostPrivacyUsecase.RequestDto(post.id, 2, True))
    stored = repository.get(post.id)
    assert stored is not None
    assert not stored.is_private


def test_image_visibility_tracks_post_privacy_and_unknown_paths() -> None:
    repository = InMemoryPostsRepository()
    post = repository.create_post(
        "Title", "Body", "Ada", image_path="posts/image.png", owner_id=1
    )
    usecase = ViewPostImageUsecase(ViewPostImageAdapter(repository))
    for viewer in [None, 1, 2]:
        assert usecase.execute(
            ViewPostImageUsecase.RequestDto("posts/image.png", viewer)
        )
        assert not usecase.execute(
            ViewPostImageUsecase.RequestDto("missing.png", viewer)
        )
    repository.set_privacy(post.id, 1, True)
    assert usecase.execute(ViewPostImageUsecase.RequestDto("posts/image.png", 1))
    for viewer in [None, 2]:
        assert not usecase.execute(
            ViewPostImageUsecase.RequestDto("posts/image.png", viewer)
        )

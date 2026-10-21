"""Unit tests for ownership/privacy and image-visibility orchestration.

AI assistance: developed by the team: Sander Sirge's changes made with Claude
(Anthropic) and those by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

from unittest.mock import MagicMock

import pytest

from adapter.db.belief.posts.update_post_privacy_adapter import UpdatePostPrivacyAdapter
from adapter.db.belief.posts.view_post_image_adapter import ViewPostImageAdapter
from core.belief.posts.update_post_privacy_usecase import (
    PostNotFoundError,
    PostOwnershipRequiredError,
    UpdatePostPrivacyUsecase,
)
from core.belief.posts.view_post_image_usecase import ViewPostImageUsecase
from testsupport.repositories import MakePost


def _privacy_usecase(posts_repository: MagicMock) -> UpdatePostPrivacyUsecase:
    return UpdatePostPrivacyUsecase(UpdatePostPrivacyAdapter(posts_repository))


def test_owner_privacy_change_returns_the_guarded_update(
    posts_repository: MagicMock, make_post: MakePost
) -> None:
    updated = make_post(owner_id=1, is_private=True, upvotes=1)
    posts_repository.set_privacy.return_value = updated

    result = _privacy_usecase(posts_repository).execute(
        UpdatePostPrivacyUsecase.RequestDto(1, 1, True)
    )

    assert result is updated
    posts_repository.set_privacy.assert_called_once_with(1, 1, True)
    posts_repository.get_for_viewer.assert_not_called()


def test_privacy_change_on_a_post_hidden_from_the_caller_is_not_found(
    posts_repository: MagicMock,
) -> None:
    posts_repository.set_privacy.return_value = None
    posts_repository.get_for_viewer.return_value = None

    with pytest.raises(PostNotFoundError):
        _privacy_usecase(posts_repository).execute(
            UpdatePostPrivacyUsecase.RequestDto(999, 1, True)
        )
    posts_repository.get_for_viewer.assert_called_once_with(999, 1)


def test_privacy_change_on_someone_elses_visible_post_requires_ownership(
    posts_repository: MagicMock, make_post: MakePost
) -> None:
    posts_repository.set_privacy.return_value = None
    posts_repository.get_for_viewer.return_value = make_post(owner_id=1)

    with pytest.raises(PostOwnershipRequiredError):
        _privacy_usecase(posts_repository).execute(
            UpdatePostPrivacyUsecase.RequestDto(1, 2, True)
        )


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("viewer", [None, 1])
def test_image_visibility_is_decided_by_the_repository(
    posts_repository: MagicMock, visible: bool, viewer: int | None
) -> None:
    posts_repository.can_view_image.return_value = visible
    usecase = ViewPostImageUsecase(ViewPostImageAdapter(posts_repository))

    request = ViewPostImageUsecase.RequestDto("posts/image.png", viewer)
    assert usecase.execute(request) is visible
    posts_repository.can_view_image.assert_called_once_with("posts/image.png", viewer)

"""Upvote/downvote usecases delegate to the repository's per-voter toggle."""

from unittest.mock import MagicMock

from adapter.db.belief.posts.downvote_post_adapter import DownvotePostAdapter
from adapter.db.belief.posts.upvote_post_adapter import UpvotePostAdapter
from core.belief.posts.downvote_post_usecase import DownvotePostUsecase
from core.belief.posts.upvote_post_usecase import UpvotePostUsecase
from testsupport.repositories import MakePost


def test_upvote_returns_the_updated_post(
    posts_repository: MagicMock, make_post: MakePost
):
    updated = make_post(upvotes=1, user_vote="up")
    posts_repository.upvote.return_value = updated
    usecase = UpvotePostUsecase(UpvotePostAdapter(posts_repository))

    result = usecase.execute(UpvotePostUsecase.RequestDto(post_id=1, voter_id="7"))

    assert result is updated
    posts_repository.upvote.assert_called_once_with(1, "7")


def test_upvote_missing_post_returns_none(posts_repository: MagicMock):
    posts_repository.upvote.return_value = None
    usecase = UpvotePostUsecase(UpvotePostAdapter(posts_repository))

    result = usecase.execute(UpvotePostUsecase.RequestDto(post_id=999, voter_id="7"))

    assert result is None


def test_downvote_returns_the_updated_post(
    posts_repository: MagicMock, make_post: MakePost
):
    updated = make_post(downvotes=1, user_vote="down")
    posts_repository.downvote.return_value = updated
    usecase = DownvotePostUsecase(DownvotePostAdapter(posts_repository))

    result = usecase.execute(DownvotePostUsecase.RequestDto(post_id=1, voter_id="7"))

    assert result is updated
    posts_repository.downvote.assert_called_once_with(1, "7")


def test_downvote_missing_post_returns_none(posts_repository: MagicMock):
    posts_repository.downvote.return_value = None
    usecase = DownvotePostUsecase(DownvotePostAdapter(posts_repository))

    result = usecase.execute(DownvotePostUsecase.RequestDto(post_id=999, voter_id="7"))

    assert result is None

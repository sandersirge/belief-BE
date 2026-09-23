from adapter.db.belief.posts.downvote_post_adapter import DownvotePostAdapter
from adapter.db.beliefdb.posts.repository.in_memory_posts_repository import (
    InMemoryPostsRepository,
)
from core.belief.posts.downvote_post_usecase import DownvotePostUsecase


def test_downvote_increments_downvotes():
    repository = InMemoryPostsRepository()
    post = repository.create_post(title="Title", content="Hello", author="anonymous")
    usecase = DownvotePostUsecase(DownvotePostAdapter(repository))

    updated = usecase.execute(
        DownvotePostUsecase.RequestDto(post_id=post.id, voter_id="voter-1")
    )

    assert updated is not None
    assert updated.downvotes == 1


def test_downvote_missing_post_returns_none():
    usecase = DownvotePostUsecase(DownvotePostAdapter(InMemoryPostsRepository()))

    result = usecase.execute(
        DownvotePostUsecase.RequestDto(post_id=999, voter_id="voter-1")
    )

    assert result is None

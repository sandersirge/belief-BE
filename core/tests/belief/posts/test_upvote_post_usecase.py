from adapter.db.belief.posts.upvote_post_adapter import UpvotePostAdapter
from adapter.db.beliefdb.posts.repository.in_memory_posts_repository import (
    InMemoryPostsRepository,
)
from core.belief.posts.upvote_post_usecase import UpvotePostUsecase


def test_upvote_increments_upvotes():
    repository = InMemoryPostsRepository()
    post = repository.create_post(title="Title", content="Hello", author="anonymous")
    usecase = UpvotePostUsecase(UpvotePostAdapter(repository))
    updated = usecase.execute(
        UpvotePostUsecase.RequestDto(post_id=post.id, voter_id="voter-1")
    )
    assert updated is not None
    assert updated.upvotes == 1


def test_upvote_missing_post_returns_none():
    usecase = UpvotePostUsecase(UpvotePostAdapter(InMemoryPostsRepository()))
    result = usecase.execute(
        UpvotePostUsecase.RequestDto(post_id=999, voter_id="voter-1")
    )
    assert result is None

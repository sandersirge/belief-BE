from adapter.db.belief.posts.list_posts_adapter import ListPostsAdapter
from adapter.db.beliefdb.posts.repository.in_memory_posts_repository import (
    InMemoryPostsRepository,
)
from core.belief.posts.list_posts_usecase import ListPostsUsecase


def test_list_posts_returns_newest_first():
    repository = InMemoryPostsRepository()
    repository.create_post(title="First title", content="First", author="anonymous")
    repository.create_post(title="Second title", content="Second", author="anonymous")
    usecase = ListPostsUsecase(ListPostsAdapter(repository))

    posts = usecase.execute(ListPostsUsecase.RequestDto(voter_id="voter-1"))

    assert posts[0].content == "Second"
    assert posts[1].content == "First"

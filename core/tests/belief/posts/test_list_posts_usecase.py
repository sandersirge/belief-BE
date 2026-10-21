# AI assistance: developed by the team: Sander Sirge's changes made with Claude
# (Anthropic) and those by Georg Lumila and Ralf Andreas Vendel with GitHub Copilot
# (auto mode, GPT-6) assisting, then reviewed and tested by the team. See
# README.md#ai-usage.
#
from unittest.mock import MagicMock

from adapter.db.belief.posts.list_posts_adapter import ListPostsAdapter
from core.belief.posts.list_posts_usecase import ListPostsUsecase
from testsupport.repositories import MakePost


def test_list_posts_returns_the_repository_order_for_the_voter(
    posts_repository: MagicMock, make_post: MakePost
):
    posts = [make_post(id=2, content="Second"), make_post(id=1, content="First")]
    posts_repository.list_posts.return_value = posts
    usecase = ListPostsUsecase(ListPostsAdapter(posts_repository))

    result = usecase.execute(ListPostsUsecase.RequestDto(voter_id="7"))

    assert result == posts
    posts_repository.list_posts.assert_called_once_with("7")

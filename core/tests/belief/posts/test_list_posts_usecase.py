# AI assistance: developed by the team: Sander Sirge's changes made with Claude
# (Anthropic) and those by Georg Lumila and Ralf Andreas Vendel with GitHub Copilot
# (auto mode, GPT-6) assisting, then reviewed and tested by the team. The paging
# tests added by Sander Sirge with Claude Code (Claude Opus 5.5, Dec 2026). See
# README.md#ai-usage.
#
from unittest.mock import MagicMock

import pytest

from adapter.db.belief.posts.list_posts_adapter import ListPostsAdapter
from core.belief.posts.list_posts_usecase import MAX_PAGE_SIZE, ListPostsUsecase
from testsupport.repositories import MakePost


def _usecase(posts_repository: MagicMock) -> ListPostsUsecase:
    return ListPostsUsecase(ListPostsAdapter(posts_repository))


def test_list_posts_returns_the_repository_order_for_the_voter(
    posts_repository: MagicMock, make_post: MakePost
):
    posts = [make_post(id=2, content="Second"), make_post(id=1, content="First")]
    posts_repository.list_posts.return_value = posts

    page = _usecase(posts_repository).execute(ListPostsUsecase.RequestDto(voter_id="7"))

    assert page == ListPostsUsecase.ResponseDto(posts=posts, next_cursor=None)
    # One row more than the default page of 20, to learn whether a next page exists.
    posts_repository.list_posts.assert_called_once_with("7", 21, None)


def test_a_full_page_points_the_next_cursor_at_its_last_post(
    posts_repository: MagicMock, make_post: MakePost
):
    posts_repository.list_posts.return_value = [
        make_post(id=3),
        make_post(id=2),
        make_post(id=1),
    ]

    page = _usecase(posts_repository).execute(
        ListPostsUsecase.RequestDto(voter_id="7", limit=2, before=4)
    )

    assert [post.id for post in page.posts] == [3, 2]
    assert page.next_cursor == 2
    posts_repository.list_posts.assert_called_once_with("7", 3, 4)


@pytest.mark.parametrize(
    ("requested", "asked_for"), [(0, 2), (-5, 2), (10_000, MAX_PAGE_SIZE + 1)]
)
def test_page_size_is_clamped(
    posts_repository: MagicMock, requested: int, asked_for: int
):
    posts_repository.list_posts.return_value = []

    _usecase(posts_repository).execute(
        ListPostsUsecase.RequestDto(voter_id="", limit=requested)
    )

    posts_repository.list_posts.assert_called_once_with("", asked_for, None)

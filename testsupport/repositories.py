"""Repository mock fixtures shared by the core and application test suites.

Storage is replaced with `create_autospec` mocks of the real repositories
instead of a second in-memory implementation or a dedicated test database:
each test states the rows the repository returns and asserts the calls the
code under test makes. Autospec keeps the mocks honest — calling a method or
argument the real repository doesn't have fails the test.
"""

from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock, create_autospec

import pytest

from adapter.db.beliefdb.auth.repository.auth_repository import AuthRepository
from adapter.db.beliefdb.posts.entity.post_entity import PostEntity
from adapter.db.beliefdb.posts.repository.posts_repository import PostsRepository

MakePost = Callable[..., PostEntity]


@pytest.fixture
def posts_repository() -> MagicMock:
    """A `PostsRepository` mock; configure return values per test."""
    return create_autospec(PostsRepository, instance=True)


@pytest.fixture
def auth_repository() -> MagicMock:
    """An `AuthRepository` mock that, by default, resolves no session."""
    repository = create_autospec(AuthRepository, instance=True)
    repository.get_user_for_session.return_value = None
    return repository


@pytest.fixture
def make_post() -> MakePost:
    """Build a `PostEntity` with sensible defaults and per-test overrides."""

    def factory(**overrides: Any) -> PostEntity:
        values: dict[str, Any] = {
            "id": 1,
            "title": "Title",
            "content": "Hello",
            "author": "ada",
            "upvotes": 0,
            "downvotes": 0,
        }
        values.update(overrides)
        return PostEntity(**values)

    return factory

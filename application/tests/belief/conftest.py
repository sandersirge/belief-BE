"""Shared fixtures for the HTTP and WebSocket integration tests.

These tests exercise FastAPI's routing, validation, cookies and dependency
wiring end-to-end, but every repository is a `create_autospec` mock (see
`testsupport.repositories`), so no database is needed. Tests state what the
repository returns and assert what the endpoints asked it to do.
"""

from collections.abc import Callable, Iterator
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from adapter.db.belief.posts.create_post_adapter import CreatePostAdapter
from adapter.db.belief.posts.downvote_post_adapter import DownvotePostAdapter
from adapter.db.belief.posts.list_posts_adapter import ListPostsAdapter
from adapter.db.belief.posts.update_post_privacy_adapter import UpdatePostPrivacyAdapter
from adapter.db.belief.posts.upvote_post_adapter import UpvotePostAdapter
from adapter.db.belief.posts.view_post_image_adapter import ViewPostImageAdapter
from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity
from adapter.security.auth_security_adapter import AuthSecurityAdapter
from adapter.web.belief.auth.auth_dependencies import SESSION_COOKIE
from adapter.web.belief.posts.posts_realtime import post_events
from application.belief_application import app
from application.composition import (
    get_auth_repository,
    get_create_post_usecase,
    get_downvote_post_usecase,
    get_list_posts_usecase,
    get_posts_repository,
    get_update_post_privacy_usecase,
    get_upvote_post_usecase,
    get_view_post_image_usecase,
)
from core.belief.posts.create_post_usecase import CreatePostUsecase
from core.belief.posts.downvote_post_usecase import DownvotePostUsecase
from core.belief.posts.list_posts_usecase import ListPostsUsecase
from core.belief.posts.update_post_privacy_usecase import UpdatePostPrivacyUsecase
from core.belief.posts.upvote_post_usecase import UpvotePostUsecase
from core.belief.posts.view_post_image_usecase import ViewPostImageUsecase
from testsupport.http import SignIn


@pytest.fixture(autouse=True)
def _mocked_storage(
    posts_repository: MagicMock,
    auth_repository: MagicMock,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[None]:
    """Wire every endpoint to this test's repository mocks.

    Uploaded images go to a per-test temporary directory instead of the
    working tree's `uploads/`.
    """
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    overrides: dict[Callable[..., object], Callable[..., object]] = {
        get_auth_repository: lambda: auth_repository,
        get_posts_repository: lambda: posts_repository,
        get_create_post_usecase: lambda: CreatePostUsecase(
            CreatePostAdapter(posts_repository)
        ),
        get_list_posts_usecase: lambda: ListPostsUsecase(
            ListPostsAdapter(posts_repository)
        ),
        get_upvote_post_usecase: lambda: UpvotePostUsecase(
            UpvotePostAdapter(posts_repository)
        ),
        get_downvote_post_usecase: lambda: DownvotePostUsecase(
            DownvotePostAdapter(posts_repository)
        ),
        get_update_post_privacy_usecase: lambda: UpdatePostPrivacyUsecase(
            UpdatePostPrivacyAdapter(posts_repository)
        ),
        get_view_post_image_usecase: lambda: ViewPostImageUsecase(
            ViewPostImageAdapter(posts_repository)
        ),
    }
    app.dependency_overrides.update(overrides)
    monkeypatch.setattr(
        post_events,
        "publish",
        lambda event_type, post_id: post_events.receive(
            event_type, post_id, posts_repository
        ),
    )
    yield
    for key in overrides:
        app.dependency_overrides.pop(key, None)


@pytest.fixture
def client() -> TestClient:
    """A fresh browser-like client with its own cookie jar."""
    return TestClient(app)


@pytest.fixture
def sign_in(auth_repository: MagicMock) -> SignIn:
    """Give a client a session cookie that the mocked repository resolves.

    Session lookups and revocations go through a per-test digest map, so
    logging out (or revoking) a session makes later lookups fail exactly as
    they would against the real table.
    """
    sessions: dict[str, AccountEntity] = {}
    auth_repository.get_user_for_session.side_effect = sessions.get
    auth_repository.revoke_session.side_effect = lambda digest: sessions.pop(
        digest, None
    )

    def sign_in(client: TestClient, account: AccountEntity) -> None:
        token = f"session-token-{account.id}"
        sessions[AuthSecurityAdapter().hash_session_token(token)] = account
        client.cookies.set(SESSION_COOKIE, token)

    return sign_in

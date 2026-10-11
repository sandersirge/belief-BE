"""Composition root helpers for building usecases with real adapters.

Kept separate from `belief_application.py` so both the FastAPI app and tests
can build the same wiring without importing FastAPI-specific request-handling
code, and to avoid a circular import between the app-assembly module (which
registers controllers) and the controllers (which need these providers for
`Depends(...)`).
"""

from functools import lru_cache

from adapter.db.belief.auth.change_password_adapter import ChangePasswordAdapter
from adapter.db.belief.auth.login_adapter import LoginAdapter
from adapter.db.belief.auth.logout_adapter import LogoutAdapter
from adapter.db.belief.auth.register_adapter import RegisterAdapter
from adapter.db.belief.auth.resolve_session_adapter import ResolveSessionAdapter
from adapter.db.belief.posts.create_post_adapter import CreatePostAdapter
from adapter.db.belief.posts.downvote_post_adapter import DownvotePostAdapter
from adapter.db.belief.posts.list_posts_adapter import ListPostsAdapter
from adapter.db.belief.posts.update_post_privacy_adapter import UpdatePostPrivacyAdapter
from adapter.db.belief.posts.upvote_post_adapter import UpvotePostAdapter
from adapter.db.belief.posts.view_post_image_adapter import ViewPostImageAdapter
from adapter.db.beliefdb.auth.repository.auth_repository import AuthRepository
from adapter.db.beliefdb.auth.repository.postgres_auth_repository import (
    PostgresAuthRepository,
)
from adapter.db.beliefdb.posts.repository.postgres_posts_repository import (
    PostgresPostsRepository,
)
from adapter.security.auth_security_adapter import AuthSecurityAdapter
from core.belief.auth.change_password_usecase import ChangePasswordUsecase
from core.belief.auth.login_usecase import LoginUsecase
from core.belief.auth.logout_usecase import LogoutUsecase
from core.belief.auth.register_usecase import RegisterUsecase
from core.belief.auth.resolve_session_usecase import ResolveSessionUsecase
from core.belief.posts.create_post_usecase import CreatePostUsecase
from core.belief.posts.downvote_post_usecase import DownvotePostUsecase
from core.belief.posts.list_posts_usecase import ListPostsUsecase
from core.belief.posts.update_post_privacy_usecase import UpdatePostPrivacyUsecase
from core.belief.posts.upvote_post_usecase import UpvotePostUsecase
from core.belief.posts.view_post_image_usecase import ViewPostImageUsecase


@lru_cache
def get_posts_repository() -> PostgresPostsRepository:
    """Return the process-wide `PostgresPostsRepository` instance.

    Cached so every call (including each request's `Depends`) shares the same
    repository instance rather than constructing a new one per request.

    Returns:
        PostgresPostsRepository: The shared repository instance.
    """
    return PostgresPostsRepository()


@lru_cache
def get_auth_repository() -> PostgresAuthRepository:
    """Return the process-wide PostgreSQL account/session repository."""
    return PostgresAuthRepository()


def get_register_usecase(repository: AuthRepository) -> RegisterUsecase:
    """Wire registration to the injected account repository and security adapter."""
    return RegisterUsecase(RegisterAdapter(repository), AuthSecurityAdapter())


def get_login_usecase(repository: AuthRepository) -> LoginUsecase:
    """Wire login to the injected account repository and security adapter."""
    return LoginUsecase(LoginAdapter(repository), AuthSecurityAdapter())


def get_logout_usecase(repository: AuthRepository) -> LogoutUsecase:
    """Wire logout to the injected account repository and security adapter."""
    return LogoutUsecase(LogoutAdapter(repository), AuthSecurityAdapter())


def get_change_password_usecase(repository: AuthRepository) -> ChangePasswordUsecase:
    """Wire password changes to atomic repository updates and security helpers."""
    return ChangePasswordUsecase(
        ChangePasswordAdapter(repository), AuthSecurityAdapter()
    )


def get_resolve_session_usecase(repository: AuthRepository) -> ResolveSessionUsecase:
    """Wire HTTP/WebSocket session resolution to non-secret account projections."""
    return ResolveSessionUsecase(
        ResolveSessionAdapter(repository), AuthSecurityAdapter()
    )


def get_create_post_usecase() -> CreatePostUsecase:
    """Build a `CreatePostUsecase` wired to the real PostgreSQL repository.

    Returns:
        CreatePostUsecase: A usecase backed by `CreatePostAdapter`, which in
        turn delegates to `PostgresPostsRepository`.
    """
    return CreatePostUsecase(CreatePostAdapter(get_posts_repository()))


def get_list_posts_usecase() -> ListPostsUsecase:
    """Build a `ListPostsUsecase` wired to the real PostgreSQL repository.

    Returns:
        ListPostsUsecase: A usecase backed by `ListPostsAdapter`, which in
        turn delegates to `PostgresPostsRepository`.
    """
    return ListPostsUsecase(ListPostsAdapter(get_posts_repository()))


def get_upvote_post_usecase() -> UpvotePostUsecase:
    """Build an `UpvotePostUsecase` wired to the real PostgreSQL repository.

    Returns:
        UpvotePostUsecase: A usecase backed by `UpvotePostAdapter`, which in
        turn delegates to `PostgresPostsRepository`.
    """
    return UpvotePostUsecase(UpvotePostAdapter(get_posts_repository()))


def get_downvote_post_usecase() -> DownvotePostUsecase:
    """Build a `DownvotePostUsecase` wired to the real PostgreSQL repository.

    Returns:
        DownvotePostUsecase: A usecase backed by `DownvotePostAdapter`, which
        in turn delegates to `PostgresPostsRepository`.
    """
    return DownvotePostUsecase(DownvotePostAdapter(get_posts_repository()))


def get_update_post_privacy_usecase() -> UpdatePostPrivacyUsecase:
    """Wire privacy authorization to the shared post repository."""
    return UpdatePostPrivacyUsecase(UpdatePostPrivacyAdapter(get_posts_repository()))


def get_view_post_image_usecase() -> ViewPostImageUsecase:
    """Wire image visibility to the shared post repository."""
    return ViewPostImageUsecase(ViewPostImageAdapter(get_posts_repository()))

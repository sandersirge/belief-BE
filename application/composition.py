"""Composition root helpers for building usecases with real adapters.

Kept separate from `belief_application.py` so both the FastAPI app and tests
can build the same wiring without importing FastAPI-specific request-handling
code, and to avoid a circular import between the app-assembly module (which
registers controllers) and the controllers (which need these providers for
`Depends(...)`).

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team, those by Ralf
Andreas Vendel made with GitHub Copilot (auto mode, GPT-6) assisting; the image
store wiring was written with Claude Code (Nov 2026). See README.md#ai-usage.
"""

from functools import lru_cache

from adapter.db.belief.auth.change_password_adapter import ChangePasswordAdapter
from adapter.db.belief.auth.login_adapter import LoginAdapter
from adapter.db.belief.auth.logout_adapter import LogoutAdapter
from adapter.db.belief.auth.register_adapter import RegisterAdapter
from adapter.db.belief.auth.resolve_session_adapter import ResolveSessionAdapter
from adapter.db.belief.health.readiness_check_adapter import ReadinessCheckAdapter
from adapter.db.belief.posts.create_post_adapter import CreatePostAdapter
from adapter.db.belief.posts.downvote_post_adapter import DownvotePostAdapter
from adapter.db.belief.posts.list_posts_adapter import ListPostsAdapter
from adapter.db.belief.posts.update_post_privacy_adapter import UpdatePostPrivacyAdapter
from adapter.db.belief.posts.upvote_post_adapter import UpvotePostAdapter
from adapter.db.belief.posts.view_post_image_adapter import ViewPostImageAdapter
from adapter.db.beliefdb.auth.repository.auth_repository import AuthRepository
from adapter.db.beliefdb.health.repository.health_repository import HealthRepository
from adapter.db.beliefdb.posts.repository.posts_repository import PostsRepository
from adapter.security.auth_security_adapter import AuthSecurityAdapter
from adapter.storage.image_store import FileImageStore, ImageStore
from application.config import get_upload_dir
from application.schema_setup import get_schema_state
from core.belief.auth.change_password_usecase import ChangePasswordUsecase
from core.belief.auth.login_usecase import LoginUsecase
from core.belief.auth.logout_usecase import LogoutUsecase
from core.belief.auth.register_usecase import RegisterUsecase
from core.belief.auth.resolve_session_usecase import ResolveSessionUsecase
from core.belief.health.readiness_check_usecase import ReadinessCheckUsecase
from core.belief.posts.create_post_usecase import CreatePostUsecase
from core.belief.posts.downvote_post_usecase import DownvotePostUsecase
from core.belief.posts.list_posts_usecase import ListPostsUsecase
from core.belief.posts.update_post_privacy_usecase import UpdatePostPrivacyUsecase
from core.belief.posts.upvote_post_usecase import UpvotePostUsecase
from core.belief.posts.view_post_image_usecase import ViewPostImageUsecase


@lru_cache
def get_posts_repository() -> PostsRepository:
    """Return the process-wide `PostsRepository` instance.

    Cached so every call (including each request's `Depends`) shares the same
    repository instance rather than constructing a new one per request.

    Returns:
        PostsRepository: The shared repository instance.
    """
    return PostsRepository()


@lru_cache
def get_auth_repository() -> AuthRepository:
    """Return the process-wide PostgreSQL account/session repository."""
    return AuthRepository()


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


async def get_readiness_check_usecase() -> ReadinessCheckUsecase:
    """Build a `ReadinessCheckUsecase` that pings the real database.

    `async` although it does no I/O: FastAPI runs a plain `def` dependency on
    its request thread pool, so under overload the readiness probe would wait
    for a thread before it even started (see `readyz`).

    Returns:
        ReadinessCheckUsecase: A usecase backed by `ReadinessCheckAdapter`,
        which in turn delegates to `HealthRepository`.
    """
    # Imported here: the live feed module is the web adapter's, and this keeps
    # importing the composition root free of it.
    from adapter.web.belief.posts.posts_realtime import post_events

    return ReadinessCheckUsecase(
        ReadinessCheckAdapter(HealthRepository()),
        get_schema_state().is_ready,
        post_events.has_listened,
    )


def get_create_post_usecase() -> CreatePostUsecase:
    """Build a `CreatePostUsecase` wired to the real PostgreSQL repository.

    Returns:
        CreatePostUsecase: A usecase backed by `CreatePostAdapter`, which in
        turn delegates to `PostsRepository`.
    """
    return CreatePostUsecase(CreatePostAdapter(get_posts_repository()))


def get_list_posts_usecase() -> ListPostsUsecase:
    """Build a `ListPostsUsecase` wired to the real PostgreSQL repository.

    Returns:
        ListPostsUsecase: A usecase backed by `ListPostsAdapter`, which in
        turn delegates to `PostsRepository`.
    """
    return ListPostsUsecase(ListPostsAdapter(get_posts_repository()))


def get_upvote_post_usecase() -> UpvotePostUsecase:
    """Build an `UpvotePostUsecase` wired to the real PostgreSQL repository.

    Returns:
        UpvotePostUsecase: A usecase backed by `UpvotePostAdapter`, which in
        turn delegates to `PostsRepository`.
    """
    return UpvotePostUsecase(UpvotePostAdapter(get_posts_repository()))


def get_downvote_post_usecase() -> DownvotePostUsecase:
    """Build a `DownvotePostUsecase` wired to the real PostgreSQL repository.

    Returns:
        DownvotePostUsecase: A usecase backed by `DownvotePostAdapter`, which
        in turn delegates to `PostsRepository`.
    """
    return DownvotePostUsecase(DownvotePostAdapter(get_posts_repository()))


def get_update_post_privacy_usecase() -> UpdatePostPrivacyUsecase:
    """Wire privacy authorization to the shared post repository."""
    return UpdatePostPrivacyUsecase(UpdatePostPrivacyAdapter(get_posts_repository()))


def get_view_post_image_usecase() -> ViewPostImageUsecase:
    """Wire image visibility to the shared post repository."""
    return ViewPostImageUsecase(ViewPostImageAdapter(get_posts_repository()))


def get_image_store() -> ImageStore:
    """Return where uploaded images are kept: the `UPLOAD_DIR` directory.

    Read on every call, so tests can point `UPLOAD_DIR` at a temporary directory.
    On Kubernetes it is the Longhorn volume `belief-be-uploads-shared`.

    Returns:
        ImageStore: The store for this process's configuration.
    """
    return FileImageStore(get_upload_dir())

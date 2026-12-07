"""Inbound HTTP adapter exposing the posts endpoints.

This module is the only posts-related code that knows about FastAPI; it
translates HTTP requests into usecase calls and maps usecase results (or a
domain "not found") onto response DTOs / HTTP status codes.

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team, those by Georg
Lumila and Ralf Andreas Vendel made with GitHub Copilot (auto mode, GPT-6)
assisting; the image store wiring was written with Claude Code (Nov 2026); the
`cast-vote` spans added by Ralf Andreas Vendel with Claude (Anthropic, Dec
2026); the `GET /posts` paging added by Sander Sirge with Claude Code (Claude
Opus 5.5, Dec 2026). See README.md#ai-usage.
"""

import uuid
from pathlib import PurePosixPath
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
)
from fastapi.responses import Response
from pydantic import BaseModel

from adapter.observability.belief_metrics import get_metrics
from adapter.observability.belief_tracing import cast_vote_span, vote_result
from adapter.storage.image_store import ImageStore
from adapter.web.belief.auth.auth_dependencies import CurrentUserDep, OptionalUserDep
from adapter.web.belief.posts.post_cursor import (
    InvalidCursorError,
    decode_cursor,
    encode_cursor,
)
from adapter.web.belief.posts.post_response import PostResponse
from application.composition import (
    get_create_post_usecase,
    get_downvote_post_usecase,
    get_image_store,
    get_list_posts_usecase,
    get_update_post_privacy_usecase,
    get_upvote_post_usecase,
    get_view_post_image_usecase,
)
from core.belief.posts.create_post_usecase import CreatePostUsecase
from core.belief.posts.downvote_post_usecase import DownvotePostUsecase
from core.belief.posts.list_posts_usecase import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    ListPostsUsecase,
)
from core.belief.posts.update_post_privacy_usecase import (
    PostNotFoundError,
    PostOwnershipRequiredError,
    UpdatePostPrivacyUsecase,
)
from core.belief.posts.upvote_post_usecase import UpvotePostUsecase
from core.belief.posts.view_post_image_usecase import ViewPostImageUsecase

router = APIRouter()

CreatePostUsecaseDep = Annotated[CreatePostUsecase, Depends(get_create_post_usecase)]
ListPostsUsecaseDep = Annotated[ListPostsUsecase, Depends(get_list_posts_usecase)]
UpvotePostUsecaseDep = Annotated[UpvotePostUsecase, Depends(get_upvote_post_usecase)]
DownvotePostUsecaseDep = Annotated[
    DownvotePostUsecase, Depends(get_downvote_post_usecase)
]
UpdatePostPrivacyUsecaseDep = Annotated[
    UpdatePostPrivacyUsecase, Depends(get_update_post_privacy_usecase)
]
ViewPostImageUsecaseDep = Annotated[
    ViewPostImageUsecase, Depends(get_view_post_image_usecase)
]
ImageStoreDep = Annotated[ImageStore, Depends(get_image_store)]

_IMAGE_EXTENSIONS = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "image/gif": ".gif",
}
_IMAGE_MEDIA_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}
_NEXT_CURSOR_HEADER = "X-Next-Cursor"
_TITLE_MAX_LENGTH = 75
_MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024


def _image_signature_matches(content_type: str, header: bytes) -> bool:
    if content_type == "image/png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/jpeg":
        return header.startswith(b"\xff\xd8\xff")
    if content_type == "image/webp":
        return header.startswith(b"RIFF") and header[8:12] == b"WEBP"
    if content_type == "image/gif":
        return header.startswith((b"GIF87a", b"GIF89a"))
    return False


def _save_image(image: UploadFile, store: ImageStore) -> str:
    content_type = image.content_type or ""
    extension = _IMAGE_EXTENSIONS.get(content_type)
    if extension is None:
        raise HTTPException(status_code=400, detail="Unsupported image type")
    image.file.seek(0, 2)
    image_size = image.file.tell()
    image.file.seek(0)
    if image_size > _MAX_IMAGE_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="Image must be 10 MiB or smaller")
    header = image.file.read(12)
    image.file.seek(0)
    if not _image_signature_matches(content_type, header):
        raise HTTPException(
            status_code=400, detail="Image content does not match its declared type"
        )
    key = f"posts/{uuid.uuid4().hex}{extension}"
    store.save(key, image.file.read())
    get_metrics().record_image_upload(image_size, content_type)
    return key


def _validate_create_post_input(
    title: str, content: str, image: UploadFile | None
) -> str:
    stripped_title = title.strip()
    if not stripped_title:
        raise HTTPException(status_code=400, detail="Title is required")
    if len(stripped_title) > _TITLE_MAX_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"Title must be at most {_TITLE_MAX_LENGTH} characters",
        )
    if not content.strip() and image is None:
        raise HTTPException(
            status_code=400, detail="Either content or an image is required"
        )
    return stripped_title


@router.post("/posts", status_code=201)
def create_post(
    usecase: CreatePostUsecaseDep,
    user: CurrentUserDep,
    store: ImageStoreDep,
    title: Annotated[str, Form()],
    content: Annotated[str, Form()] = "",
    is_anonymous: Annotated[bool, Form()] = False,
    image: Annotated[UploadFile | None, File()] = None,
) -> PostResponse:
    """Create a new post.

    Args:
        usecase: The create-post usecase, injected per request.
        title: The title of the new post. Required, at most
            75 characters after stripping surrounding whitespace.
        content: The content of the new post. Optional as long as `image`
            is provided; at least one of the two is required.
        user: The authenticated post owner.
        is_anonymous: Whether to display "anonymous" instead of the username.
        image: An optional image file to attach to the post.
        store: Where the image is kept.

    Returns:
        PostResponse: The newly created post.
    """
    stripped_title = _validate_create_post_input(title, content, image)
    image_path = _save_image(image, store) if image is not None else None
    user_id = user.id
    entity = usecase.execute(
        CreatePostUsecase.RequestDto(
            title=stripped_title,
            content=content,
            author=user.username,
            image_path=image_path,
            owner_id=user_id,
            is_anonymous=is_anonymous,
        )
    )
    _publish_post_event("post.created", entity.id)
    return PostResponse.from_entity(entity, user_id)


@router.get("/posts")
def list_posts(
    usecase: ListPostsUsecaseDep,
    user: OptionalUserDep,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
) -> list[PostResponse]:
    """List one page of posts, newest first.

    The body stays a plain array of posts. When more posts follow, the
    `X-Next-Cursor` response header carries the cursor of the next page;
    the last page has no such header.

    Args:
        usecase: The list-posts usecase, injected per request.
        user: The signed-in viewer, if any.
        response: Carries the `X-Next-Cursor` header.
        limit: Page size, 1 to 100; 20 by default.
        cursor: The `X-Next-Cursor` of the previous page; omit for the newest.

    Returns:
        list[PostResponse]: Up to `limit` posts.
    """
    try:
        before = decode_cursor(cursor) if cursor is not None else None
    except InvalidCursorError as error:
        raise HTTPException(status_code=400, detail="Invalid cursor") from error
    viewer_id = user.id if user else None
    page = usecase.execute(
        ListPostsUsecase.RequestDto(
            voter_id=str(viewer_id) if viewer_id else "", limit=limit, before=before
        )
    )
    if page.next_cursor is not None:
        response.headers[_NEXT_CURSOR_HEADER] = encode_cursor(page.next_cursor)
    return [PostResponse.from_entity(entity, viewer_id) for entity in page.posts]


@router.post("/posts/{post_id}/upvote")
def upvote_post(
    post_id: int,
    usecase: UpvotePostUsecaseDep,
    user: CurrentUserDep,
) -> PostResponse:
    """Upvote a post.

    Args:
        post_id: The id of the post to upvote.
        usecase: The upvote-post usecase, injected per request.

    Returns:
        PostResponse: The updated post.
    """
    with cast_vote_span(post_id, "up") as span:
        entity = usecase.execute(
            UpvotePostUsecase.RequestDto(post_id=post_id, voter_id=str(user.id))
        )
        span.set_attribute(
            "vote.result",
            "not_found" if entity is None else vote_result(entity.user_vote, "up"),
        )
    if entity is None:
        raise HTTPException(status_code=404, detail="Post not found")
    get_metrics().record_vote("up")
    _publish_post_event("post.updated", entity.id)
    return PostResponse.from_entity(entity, user.id)


@router.post("/posts/{post_id}/downvote")
def downvote_post(
    post_id: int,
    usecase: DownvotePostUsecaseDep,
    user: CurrentUserDep,
) -> PostResponse:
    """Downvote a post.

    Args:
        post_id: The id of the post to downvote.
        usecase: The downvote-post usecase, injected per request.

    Returns:
        PostResponse: The updated post.
    """
    with cast_vote_span(post_id, "down") as span:
        entity = usecase.execute(
            DownvotePostUsecase.RequestDto(post_id=post_id, voter_id=str(user.id))
        )
        span.set_attribute(
            "vote.result",
            "not_found" if entity is None else vote_result(entity.user_vote, "down"),
        )
    if entity is None:
        raise HTTPException(status_code=404, detail="Post not found")
    get_metrics().record_vote("down")
    _publish_post_event("post.updated", entity.id)
    return PostResponse.from_entity(entity, user.id)


class PrivacyRequest(BaseModel):
    """Requested post visibility."""

    is_private: bool


def _publish_post_event(event_type: str, post_id: int) -> None:
    from adapter.web.belief.posts.posts_realtime import post_events

    post_events.publish(event_type, post_id)


@router.patch("/posts/{post_id}/privacy")
def update_post_privacy(
    post_id: int,
    request: PrivacyRequest,
    user: CurrentUserDep,
    usecase: UpdatePostPrivacyUsecaseDep,
) -> PostResponse:
    """Change a post's visibility for its owner only."""
    user_id = user.id
    try:
        entity = usecase.execute(
            UpdatePostPrivacyUsecase.RequestDto(
                post_id=post_id, owner_id=user_id, is_private=request.is_private
            )
        )
    except PostNotFoundError as error:
        raise HTTPException(status_code=404, detail="Post not found") from error
    except PostOwnershipRequiredError as error:
        raise HTTPException(
            status_code=403, detail="Only the post owner may change privacy"
        ) from error
    _publish_post_event("post.updated", post_id)
    return PostResponse.from_entity(entity, user_id)


@router.get("/uploads/{image_path:path}", include_in_schema=False)
def get_post_image(
    image_path: str,
    user: OptionalUserDep,
    usecase: ViewPostImageUsecaseDep,
    store: ImageStoreDep,
) -> Response:
    """Serve an uploaded image only if its post is visible to the viewer."""
    viewer_id = user.id if user else None
    if not usecase.execute(
        ViewPostImageUsecase.RequestDto(image_path=image_path, viewer_id=viewer_id)
    ):
        raise HTTPException(status_code=404, detail="Image not found")
    media_type = _IMAGE_MEDIA_TYPES.get(PurePosixPath(image_path).suffix.lower())
    if media_type is None:
        raise HTTPException(status_code=404, detail="Image not found")
    data = store.load(image_path)
    if data is None:
        raise HTTPException(status_code=404, detail="Image not found")
    return Response(
        data,
        media_type=media_type,
        headers={
            "Cache-Control": "private, no-store",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "X-Content-Type-Options": "nosniff",
        },
    )

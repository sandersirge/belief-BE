"""Inbound HTTP adapter exposing the posts endpoints.

This module is the only posts-related code that knows about FastAPI; it
translates HTTP requests into usecase calls and maps usecase results (or a
domain "not found") onto response DTOs / HTTP status codes.
"""

import uuid
from pathlib import Path
from typing import Annotated

from fastapi import (
    APIRouter,
    Cookie,
    Depends,
    File,
    Form,
    HTTPException,
    Response,
    UploadFile,
)

from adapter.web.belief.posts.post_response import PostResponse
from application.composition import (
    get_create_post_usecase,
    get_downvote_post_usecase,
    get_list_posts_usecase,
    get_upvote_post_usecase,
)
from application.config import get_upload_dir
from core.belief.posts.create_post_usecase import CreatePostUsecase
from core.belief.posts.downvote_post_usecase import DownvotePostUsecase
from core.belief.posts.list_posts_usecase import ListPostsUsecase
from core.belief.posts.upvote_post_usecase import UpvotePostUsecase

router = APIRouter()

CreatePostUsecaseDep = Annotated[CreatePostUsecase, Depends(get_create_post_usecase)]
ListPostsUsecaseDep = Annotated[ListPostsUsecase, Depends(get_list_posts_usecase)]
UpvotePostUsecaseDep = Annotated[UpvotePostUsecase, Depends(get_upvote_post_usecase)]
DownvotePostUsecaseDep = Annotated[
    DownvotePostUsecase, Depends(get_downvote_post_usecase)
]

VOTER_ID_COOKIE = "voter_id"


def _get_or_create_voter_id(
    response: Response,
    voter_id: Annotated[str | None, Cookie(alias=VOTER_ID_COOKIE)] = None,
) -> str:
    if voter_id is None:
        voter_id = str(uuid.uuid4())
        response.set_cookie(
            VOTER_ID_COOKIE,
            voter_id,
            httponly=True,
            samesite="lax",
            max_age=60 * 60 * 24 * 365,
            path="/",
        )
    return voter_id


VoterIdDep = Annotated[str, Depends(_get_or_create_voter_id)]

_ALLOWED_CONTENT_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif"}
_TITLE_MAX_LENGTH = 75
_MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024


def _save_image(image: UploadFile) -> str:
    if image.content_type not in _ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported image type")
    image.file.seek(0, 2)
    image_size = image.file.tell()
    image.file.seek(0)
    if image_size > _MAX_IMAGE_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="Image must be 10 MiB or smaller")
    upload_dir = Path(get_upload_dir()) / "posts"
    upload_dir.mkdir(parents=True, exist_ok=True)
    extension = Path(image.filename or "").suffix or ".bin"
    filename = f"{uuid.uuid4().hex}{extension}"
    (upload_dir / filename).write_bytes(image.file.read())
    return f"posts/{filename}"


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
    title: Annotated[str, Form()],
    content: Annotated[str, Form()] = "",
    author: Annotated[str | None, Form()] = None,
    image: Annotated[UploadFile | None, File()] = None,
) -> PostResponse:
    """Create a new post.

    Args:
        usecase: The create-post usecase, injected per request.
        title: The title of the new post. Required, at most
            75 characters after stripping surrounding whitespace.
        content: The content of the new post. Optional as long as `image`
            is provided; at least one of the two is required.
        author: Optional display name; defaults to "anonymous" if blank.
        image: An optional image file to attach to the post.

    Returns:
        PostResponse: The newly created post.
    """
    stripped_title = _validate_create_post_input(title, content, image)
    image_path = _save_image(image) if image is not None else None
    entity = usecase.execute(
        CreatePostUsecase.RequestDto(
            title=stripped_title, content=content, author=author, image_path=image_path
        )
    )
    return PostResponse.from_entity(entity)


@router.get("/posts")
def list_posts(
    usecase: ListPostsUsecaseDep, voter_id: VoterIdDep
) -> list[PostResponse]:
    """List all posts, newest first.

    Args:
        usecase: The list-posts usecase, injected per request.

    Returns:
        list[PostResponse]: All posts.
    """
    entities = usecase.execute(ListPostsUsecase.RequestDto(voter_id=voter_id))
    return [PostResponse.from_entity(entity) for entity in entities]


@router.post("/posts/{post_id}/upvote")
def upvote_post(
    post_id: int, usecase: UpvotePostUsecaseDep, voter_id: VoterIdDep
) -> PostResponse:
    """Upvote a post.

    Args:
        post_id: The id of the post to upvote.
        usecase: The upvote-post usecase, injected per request.

    Returns:
        PostResponse: The updated post.
    """
    entity = usecase.execute(
        UpvotePostUsecase.RequestDto(post_id=post_id, voter_id=voter_id)
    )
    if entity is None:
        raise HTTPException(status_code=404, detail="Post not found")
    return PostResponse.from_entity(entity)


@router.post("/posts/{post_id}/downvote")
def downvote_post(
    post_id: int, usecase: DownvotePostUsecaseDep, voter_id: VoterIdDep
) -> PostResponse:
    """Downvote a post.

    Args:
        post_id: The id of the post to downvote.
        usecase: The downvote-post usecase, injected per request.

    Returns:
        PostResponse: The updated post.
    """
    entity = usecase.execute(
        DownvotePostUsecase.RequestDto(post_id=post_id, voter_id=voter_id)
    )
    if entity is None:
        raise HTTPException(status_code=404, detail="Post not found")
    return PostResponse.from_entity(entity)

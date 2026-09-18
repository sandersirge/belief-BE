"""Inbound HTTP adapter exposing the posts endpoints.

This module is the only posts-related code that knows about FastAPI; it
translates HTTP requests into usecase calls and maps usecase results (or a
domain "not found") onto response DTOs / HTTP status codes.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from adapter.web.belief.posts.post_response import PostResponse
from application.composition import (
    get_create_post_usecase,
    get_downvote_post_usecase,
    get_list_posts_usecase,
    get_upvote_post_usecase,
)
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


class PostCreateRequest(BaseModel):
    """Data required to create a new post."""

    content: str
    author: str | None = None


@router.post("/posts", status_code=201)
def create_post(post: PostCreateRequest, usecase: CreatePostUsecaseDep) -> PostResponse:
    """Create a new post.

    Args:
        post: The content and optional author of the new post.
        usecase: The create-post usecase, injected per request.

    Returns:
        PostResponse: The newly created post.
    """
    entity = usecase.execute(
        CreatePostUsecase.RequestDto(content=post.content, author=post.author)
    )
    return PostResponse.from_entity(entity)


@router.get("/posts")
def list_posts(usecase: ListPostsUsecaseDep) -> list[PostResponse]:
    """List all posts, newest first.

    Args:
        usecase: The list-posts usecase, injected per request.

    Returns:
        list[PostResponse]: All posts.
    """
    return [PostResponse.from_entity(entity) for entity in usecase.execute()]


@router.post("/posts/{post_id}/upvote")
def upvote_post(post_id: int, usecase: UpvotePostUsecaseDep) -> PostResponse:
    """Upvote a post.

    Args:
        post_id: The id of the post to upvote.
        usecase: The upvote-post usecase, injected per request.

    Returns:
        PostResponse: The updated post.
    """
    entity = usecase.execute(UpvotePostUsecase.RequestDto(post_id=post_id))
    if entity is None:
        raise HTTPException(status_code=404, detail="Post not found")
    return PostResponse.from_entity(entity)


@router.post("/posts/{post_id}/downvote")
def downvote_post(post_id: int, usecase: DownvotePostUsecaseDep) -> PostResponse:
    """Downvote a post.

    Args:
        post_id: The id of the post to downvote.
        usecase: The downvote-post usecase, injected per request.

    Returns:
        PostResponse: The updated post.
    """
    entity = usecase.execute(DownvotePostUsecase.RequestDto(post_id=post_id))
    if entity is None:
        raise HTTPException(status_code=404, detail="Post not found")
    return PostResponse.from_entity(entity)

"""Inbound HTTP adapter exposing the posts endpoints.

This module is the only posts-related code that knows about FastAPI; it
translates HTTP requests into calls against the framework-free domain layer
and maps domain "not found" results onto HTTP 404 responses.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.domain.posts.service import PostsService

router = APIRouter()
_posts_service = PostsService()


class PostCreate(BaseModel):
    """Data required to create a new post."""

    content: str
    author: str | None = None


@router.post("/posts", status_code=201)
def create_post(post: PostCreate) -> dict:
    """Create a new post.

    Args:
        post: The content and optional author of the new post.

    Returns:
        dict: The newly created post.
    """
    return _posts_service.create_post(post.content, post.author)


@router.get("/posts")
def list_posts() -> list[dict]:
    """List all posts, newest first.

    Returns:
        list[dict]: All posts.
    """
    return _posts_service.list_posts()


@router.post("/posts/{post_id}/upvote")
def upvote_post(post_id: int) -> dict:
    """Upvote a post.

    Args:
        post_id: The id of the post to upvote.

    Returns:
        dict: The updated post.
    """
    post = _posts_service.upvote(post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    return post


@router.post("/posts/{post_id}/downvote")
def downvote_post(post_id: int) -> dict:
    """Downvote a post.

    Args:
        post_id: The id of the post to downvote.

    Returns:
        dict: The updated post.
    """
    post = _posts_service.downvote(post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    return post

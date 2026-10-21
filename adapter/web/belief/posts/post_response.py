"""Response DTO for the posts endpoints.

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team, those by Georg
Lumila and Ralf Andreas Vendel made with GitHub Copilot (auto mode, GPT-6)
assisting. See README.md#ai-usage.
"""

from __future__ import annotations

from pydantic import BaseModel

from adapter.db.beliefdb.posts.entity.post_entity import PostEntity
from application.config import get_public_base_url


class PostResponse(BaseModel):
    """A single post as returned to HTTP clients."""

    id: int
    title: str
    content: str
    author: str
    upvotes: int
    downvotes: int
    image_url: str | None = None
    user_vote: str | None = None
    is_private: bool
    is_anonymous: bool
    is_owner: bool

    @classmethod
    def from_entity(
        cls, entity: PostEntity, viewer_id: int | None = None
    ) -> PostResponse:
        """Build a response DTO from a `PostEntity`.

        Args:
            entity: The post entity returned by a usecase.

        Returns:
            PostResponse: The HTTP-facing representation of the post.
        """
        return cls(
            id=entity.id,
            title=entity.title,
            content=entity.content,
            author=entity.author,
            upvotes=entity.upvotes,
            downvotes=entity.downvotes,
            image_url=f"{get_public_base_url()}/uploads/{entity.image_path}"
            if entity.image_path
            else None,
            user_vote=entity.user_vote,
            is_private=entity.is_private,
            is_anonymous=entity.is_anonymous,
            is_owner=viewer_id is not None and entity.owner_id == viewer_id,
        )

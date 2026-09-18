"""Response DTO for the posts endpoints."""

from pydantic import BaseModel

from adapter.db.beliefdb.posts.entity.post_entity import PostEntity


class PostResponse(BaseModel):
    """A single post as returned to HTTP clients."""

    id: int
    content: str
    author: str
    upvotes: int
    downvotes: int

    @classmethod
    def from_entity(cls, entity: PostEntity) -> "PostResponse":
        """Build a response DTO from a `PostEntity`.

        Args:
            entity: The post entity returned by a usecase.

        Returns:
            PostResponse: The HTTP-facing representation of the post.
        """
        return cls(
            id=entity.id,
            content=entity.content,
            author=entity.author,
            upvotes=entity.upvotes,
            downvotes=entity.downvotes,
        )

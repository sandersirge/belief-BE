"""The `posts` table entity: the shape of a post as stored in the database."""

from dataclasses import dataclass


@dataclass
class PostEntity:
    """A single post row from the `posts` table."""

    id: int
    title: str
    content: str
    author: str
    upvotes: int
    downvotes: int
    image_path: str | None = None
    user_vote: str | None = None

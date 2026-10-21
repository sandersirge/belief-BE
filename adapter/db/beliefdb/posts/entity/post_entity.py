"""The `posts` table entity: the shape of a post as stored in the database.

AI assistance: developed by Georg Lumila and Ralf Andreas Vendel with GitHub
Copilot (auto mode, GPT-6) assisting, then reviewed and tested by the team. See
README.md#ai-usage.
"""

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
    owner_id: int | None = None
    is_private: bool = False
    is_anonymous: bool = False

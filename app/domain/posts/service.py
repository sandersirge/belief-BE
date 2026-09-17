"""Domain logic for posts: creating, listing, and voting."""


class PostsService:
    """Holds posts and the business rules for creating and voting on them."""

    def __init__(self) -> None:
        """Initialize empty in-memory storage for posts."""
        self._posts: list[dict] = []
        self._next_id: int = 1

    def create_post(self, content: str, author: str | None = None) -> dict:
        """Create a new post.

        Args:
            content: The text content of the post.
            author: Optional display name. Defaults to "anonymous" if empty or missing.

        Returns:
            The newly created post as a dict.
        """
        resolved_author = (author or "").strip() or "anonymous"
        post = {
            "id": self._next_id,
            "content": content,
            "author": resolved_author,
            "upvotes": 0,
            "downvotes": 0,
        }
        self._posts.append(post)
        self._next_id += 1
        return post

    def list_posts(self) -> list[dict]:
        """Return all posts, newest first.

        Returns:
            list[dict]: All posts, most recently created first.
        """
        return list(reversed(self._posts))

    def _find_post(self, post_id: int) -> dict | None:
        """Look up a post by id.

        Args:
            post_id: The id of the post to find.

        Returns:
            dict | None: The matching post, or None if no post has that id.
        """
        for post in self._posts:
            if post["id"] == post_id:
                return post
        return None

    def upvote(self, post_id: int) -> dict | None:
        """Increment a post's upvote count.

        Args:
            post_id: The id of the post to upvote.

        Returns:
            dict | None: The updated post, or None if no post has that id.
        """
        post = self._find_post(post_id)
        if post is not None:
            post["upvotes"] += 1
        return post

    def downvote(self, post_id: int) -> dict | None:
        """Increment a post's downvote count.

        Args:
            post_id: The id of the post to downvote.

        Returns:
            dict | None: The updated post, or None if no post has that id.
        """
        post = self._find_post(post_id)
        if post is not None:
            post["downvotes"] += 1
        return post

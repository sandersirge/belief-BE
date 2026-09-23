"""In-memory implementation of the `PostsRepository` port.

Used both as a fast, DB-free double for unit/controller tests and as a
lightweight local fallback if one is ever needed outside a database context.
"""

from adapter.db.beliefdb.posts.entity.post_entity import PostEntity
from adapter.db.beliefdb.posts.repository.posts_repository import PostsRepository


class InMemoryPostsRepository(PostsRepository):
    """Holds posts in a plain Python list; no persistence across restarts."""

    def __init__(self) -> None:
        """Initialize empty in-memory storage for posts."""
        self._posts: list[PostEntity] = []
        self._next_id: int = 1

    def create_post(
        self, title: str, content: str, author: str, image_path: str | None = None
    ) -> PostEntity:
        """Persist a new post and return it.

        Args:
            title: The title of the post.
            content: The text content of the post.
            author: The already-resolved display name.
            image_path: Relative path of the uploaded image, if any.

        Returns:
            PostEntity: The newly created post, including its assigned id.
        """
        post = PostEntity(
            id=self._next_id,
            title=title,
            content=content,
            author=author,
            upvotes=0,
            downvotes=0,
            image_path=image_path,
        )
        self._posts.append(post)
        self._next_id += 1
        return post

    def list_posts(self) -> list[PostEntity]:
        """Return all posts, newest first.

        Returns:
            list[PostEntity]: All posts, most recently created first.
        """
        return list(reversed(self._posts))

    def get(self, post_id: int) -> PostEntity | None:
        """Look up a post by id.

        Args:
            post_id: The id of the post to find.

        Returns:
            PostEntity | None: The matching post, or None if no post has that id.
        """
        for post in self._posts:
            if post.id == post_id:
                return post
        return None

    def upvote(self, post_id: int) -> PostEntity | None:
        """Increment a post's upvote count and return the updated post.

        Args:
            post_id: The id of the post to upvote.

        Returns:
            PostEntity | None: The updated post, or None if no post has that id.
        """
        post = self.get(post_id)
        if post is not None:
            post.upvotes += 1
        return post

    def downvote(self, post_id: int) -> PostEntity | None:
        """Increment a post's downvote count and return the updated post.

        Args:
            post_id: The id of the post to downvote.

        Returns:
            PostEntity | None: The updated post, or None if no post has that id.
        """
        post = self.get(post_id)
        if post is not None:
            post.downvotes += 1
        return post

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
        # (post_id, voter_id) -> "up" | "down"
        self._votes: dict[tuple[int, str], str] = {}

    def create_post(
        self,
        title: str,
        content: str,
        author: str,
        image_path: str | None = None,
        owner_id: int | None = None,
        is_anonymous: bool = False,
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
            owner_id=owner_id,
            is_anonymous=is_anonymous,
        )
        self._posts.append(post)
        self._next_id += 1
        return post

    def list_posts(self, voter_id: str) -> list[PostEntity]:
        """Return all posts, newest first, annotated with `voter_id`'s vote.

        Args:
            voter_id: Opaque identifier of the current voter.

        Returns:
            list[PostEntity]: All posts, most recently created first.
        """
        result = []
        viewer_id = int(voter_id) if voter_id.isdigit() else None
        for post in reversed(self._posts):
            if post.is_private and post.owner_id != viewer_id:
                continue
            user_vote = self._votes.get((post.id, voter_id))
            result.append(PostEntity(**{**post.__dict__, "user_vote": user_vote}))
        return result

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

    def get_for_viewer(self, post_id: int, viewer_id: int | None) -> PostEntity | None:
        post = self.get(post_id)
        if post is not None and post.is_private and post.owner_id != viewer_id:
            return None
        if post is None:
            return None
        user_vote = self._votes.get((post_id, str(viewer_id))) if viewer_id else None
        return PostEntity(**{**post.__dict__, "user_vote": user_vote})

    def set_privacy(
        self, post_id: int, owner_id: int, is_private: bool
    ) -> PostEntity | None:
        post = self.get(post_id)
        if post is None or post.owner_id != owner_id:
            return None
        post.is_private = is_private
        return self.get_for_viewer(post_id, owner_id)

    def can_view_image(self, image_path: str, viewer_id: int | None) -> bool:
        return any(
            post.image_path == image_path
            and (not post.is_private or post.owner_id == viewer_id)
            for post in self._posts
        )

    def upvote(self, post_id: int, voter_id: str) -> PostEntity | None:
        """Register an upvote from `voter_id` and return the updated post.

        Clicking the same direction again removes the vote; clicking the
        opposite direction switches it.

        Args:
            post_id: The id of the post to upvote.
            voter_id: Opaque identifier of the voter.

        Returns:
            PostEntity | None: The updated post, or None if no post has that id.
        """
        return self._register_vote(post_id, voter_id, "up")

    def downvote(self, post_id: int, voter_id: str) -> PostEntity | None:
        """Register a downvote from `voter_id` and return the updated post.

        Clicking the same direction again removes the vote; clicking the
        opposite direction switches it.

        Args:
            post_id: The id of the post to downvote.
            voter_id: Opaque identifier of the voter.

        Returns:
            PostEntity | None: The updated post, or None if no post has that id.
        """
        return self._register_vote(post_id, voter_id, "down")

    def _register_vote(
        self, post_id: int, voter_id: str, direction: str
    ) -> PostEntity | None:
        post = self.get(post_id)
        viewer_id = int(voter_id) if voter_id.isdigit() else None
        if post is None or (post.is_private and post.owner_id != viewer_id):
            return None

        key = (post_id, voter_id)
        existing = self._votes.get(key)

        if existing is None:
            self._votes[key] = direction
            if direction == "up":
                post.upvotes += 1
            else:
                post.downvotes += 1
        elif existing == direction:
            del self._votes[key]
            if direction == "up":
                post.upvotes -= 1
            else:
                post.downvotes -= 1
        else:
            self._votes[key] = direction
            if direction == "up":
                post.upvotes += 1
                post.downvotes -= 1
            else:
                post.downvotes += 1
                post.upvotes -= 1

        # Annotate with voter_id's current vote (None if just toggled off),
        # same as list_posts — without this the response always looked like
        # the voter hadn't voted, even though the count above was updated.
        user_vote = self._votes.get(key)
        return PostEntity(**{**post.__dict__, "user_vote": user_vote})

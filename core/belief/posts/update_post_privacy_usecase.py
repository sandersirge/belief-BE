"""Change a post's visibility only for its authenticated owner."""

from __future__ import annotations

from dataclasses import dataclass

from adapter.db.belief.posts.update_post_privacy_adapter import UpdatePostPrivacyAdapter
from adapter.db.beliefdb.posts.entity.post_entity import PostEntity


class PostNotFoundError(Exception):
    """The requested post does not exist."""


class PostOwnershipRequiredError(Exception):
    """Only the owner may change a post's privacy."""


class UpdatePostPrivacyUsecase:
    """Apply ownership authorization, retaining the atomic repository guard."""

    @dataclass
    class RequestDto:
        """Requested visibility and authenticated actor."""

        post_id: int
        owner_id: int
        is_private: bool

    def __init__(self, adapter: UpdatePostPrivacyAdapter) -> None:
        self._adapter = adapter

    def execute(self, request: UpdatePostPrivacyUsecase.RequestDto) -> PostEntity:
        """Change visibility through the repository's atomic ownership guard.

        Raises:
            PostNotFoundError: No post exists for the requested id.
            PostOwnershipRequiredError: The caller does not own the existing post.
        """
        entity = self._adapter.set_privacy(
            request.post_id, request.owner_id, request.is_private
        )
        if entity is None:
            if self._adapter.get(request.post_id) is None:
                raise PostNotFoundError
            raise PostOwnershipRequiredError
        return entity

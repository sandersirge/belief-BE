"""Change a post's visibility only for its authenticated owner.

AI assistance: developed by Georg Lumila and Ralf Andreas Vendel with GitHub
Copilot (auto mode, GPT-6) assisting, then reviewed and tested by the team. See
README.md#ai-usage.
"""

from __future__ import annotations

from dataclasses import dataclass

from adapter.db.belief.posts.update_post_privacy_adapter import UpdatePostPrivacyAdapter
from adapter.db.beliefdb.posts.entity.post_entity import PostEntity


class PostNotFoundError(Exception):
    """The requested post does not exist or is not visible to the caller."""


class PostOwnershipRequiredError(Exception):
    """The post is visible to the caller, but only its owner may change privacy."""


class UpdatePostPrivacyUsecase:
    """Apply ownership authorization, retaining the atomic repository guard."""

    @dataclass
    class RequestDto:
        """Requested visibility and authenticated actor."""

        post_id: int
        owner_id: int
        is_private: bool

    def __init__(self, adapter: UpdatePostPrivacyAdapter) -> None:
        """Initialize the usecase with its storage adapter.

        Args:
            adapter: Usecase-specific adapter wrapping the posts repository's
                ownership-guarded privacy update and viewer-aware lookup.
        """
        self._adapter = adapter

    def execute(self, request: UpdatePostPrivacyUsecase.RequestDto) -> PostEntity:
        """Change visibility through the repository's atomic ownership guard.

        A post that is private to another user is reported as not found, so
        callers cannot learn that it exists.

        Args:
            request: The post id, the authenticated caller, and the requested
                visibility.

        Returns:
            PostEntity: The updated post as seen by its owner.

        Raises:
            PostNotFoundError: No post exists for the id, or it is private to
                another user.
            PostOwnershipRequiredError: The post is visible to the caller but
                owned by someone else.
        """
        entity = self._adapter.set_privacy(
            request.post_id, request.owner_id, request.is_private
        )
        if entity is None:
            if self._adapter.get_for_viewer(request.post_id, request.owner_id) is None:
                raise PostNotFoundError
            raise PostOwnershipRequiredError
        return entity

"""Authorize viewing a post image; file transport stays in the web adapter.

AI assistance: developed by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

from __future__ import annotations

from dataclasses import dataclass

from adapter.db.belief.posts.view_post_image_adapter import ViewPostImageAdapter


class ViewPostImageUsecase:
    """Allow images only when their associated post is visible to the viewer."""

    @dataclass
    class RequestDto:
        """Relative image path and optional authenticated viewer."""

        image_path: str
        viewer_id: int | None

    def __init__(self, adapter: ViewPostImageAdapter) -> None:
        self._adapter = adapter

    def execute(self, request: ViewPostImageUsecase.RequestDto) -> bool:
        """Check associated-post visibility without disclosing hidden post data."""
        return self._adapter.can_view_image(request.image_path, request.viewer_id)

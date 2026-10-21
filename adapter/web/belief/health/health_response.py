"""Response DTO for the health endpoint.

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team. See
README.md#ai-usage.
"""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """The current health state of the application, as returned over HTTP."""

    status: str

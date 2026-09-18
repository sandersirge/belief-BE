"""Response DTO for the health endpoint."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """The current health state of the application, as returned over HTTP."""

    status: str

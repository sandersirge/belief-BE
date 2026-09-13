"""Inbound HTTP adapter exposing the health check endpoint.

This is the only module that knows about FastAPI for health reporting; it
translates HTTP requests into calls against the framework-free domain layer.
"""

from fastapi import APIRouter

from app.domain.health.service import HealthService

router = APIRouter()
_health_service = HealthService()


@router.get("/health")
def health() -> dict[str, str]:
    """Return the service health state.

    Returns:
        dict[str, str]: A JSON payload with the service status.
    """
    return _health_service.get_status()

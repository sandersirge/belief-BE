"""Inbound HTTP adapter exposing the health check endpoint.

This is the only module that knows about FastAPI for health reporting; it
translates HTTP requests into calls against the framework-free usecase layer.

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team. See
README.md#ai-usage.
"""

from typing import Annotated

from fastapi import APIRouter, Depends

from adapter.web.belief.health.health_response import HealthResponse
from core.belief.health.health_check_usecase import HealthCheckUsecase

router = APIRouter()


def get_health_check_usecase() -> HealthCheckUsecase:
    """Build the health-check usecase.

    Trivial and dependency-free, so this provider lives beside the
    controller rather than in `application.composition`.

    Returns:
        HealthCheckUsecase: A fresh usecase instance.
    """
    return HealthCheckUsecase()


HealthCheckUsecaseDep = Annotated[HealthCheckUsecase, Depends(get_health_check_usecase)]


@router.get("/health")
def health(usecase: HealthCheckUsecaseDep) -> HealthResponse:
    """Return the service health state.

    Args:
        usecase: The health-check usecase, injected per request.

    Returns:
        HealthResponse: The service health payload.
    """
    result = usecase.execute()
    return HealthResponse(status=result["status"])

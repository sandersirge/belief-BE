"""Inbound HTTP adapter exposing the health, liveness and readiness endpoints.

This is the only module that knows about FastAPI for health reporting; it
translates HTTP requests into calls against the framework-free usecase layer.

- `/health`: the original check, kept for the smoke tests and the frontend.
- `/healthz`: liveness. No I/O, so a slow database never gets the pod
  restarted.
- `/readyz`: readiness. 503 while PostgreSQL is unreachable, so Kubernetes
  stops routing to the pod until the database is back.

AI assistance: first version generated with Claude (Anthropic), then reviewed,
run and tested by the developer; later changes by the team. See
README.md#ai-usage. `/healthz` and `/readyz` written with Claude (Anthropic,
Nov 2026), then reviewed, run and tested by the developer. `/readyz` moved off
the request thread pool by Sander Sirge with Claude Code (Claude Opus 5.5, Dec
2026).
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from adapter.web.belief.health.health_response import HealthResponse
from application.composition import get_readiness_check_usecase
from core.belief.health.health_check_usecase import HealthCheckUsecase
from core.belief.health.readiness_check_usecase import ReadinessCheckUsecase

router = APIRouter()

# The readiness ping's own threads. A probe comes every 5 s and the ping takes
# milliseconds; the second thread covers a ping that hangs until its timeouts.
_READINESS_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="readyz")


def get_health_check_usecase() -> HealthCheckUsecase:
    """Build the health-check usecase.

    Trivial and dependency-free, so this provider lives beside the
    controller rather than in `application.composition`.

    Returns:
        HealthCheckUsecase: A fresh usecase instance.
    """
    return HealthCheckUsecase()


HealthCheckUsecaseDep = Annotated[HealthCheckUsecase, Depends(get_health_check_usecase)]
ReadinessCheckUsecaseDep = Annotated[
    ReadinessCheckUsecase, Depends(get_readiness_check_usecase)
]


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


@router.get("/healthz")
def healthz(usecase: HealthCheckUsecaseDep) -> HealthResponse:
    """Liveness: the process is running and can answer HTTP.

    Args:
        usecase: The health-check usecase, injected per request.

    Returns:
        HealthResponse: Always `{"status": "ok"}` with status 200.
    """
    return HealthResponse(status=usecase.execute()["status"])


@router.get(
    "/readyz",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": HealthResponse}},
)
async def readyz(
    usecase: ReadinessCheckUsecaseDep, response: Response
) -> HealthResponse:
    """Readiness: the backend can serve requests because PostgreSQL answers.

    Runs outside FastAPI's request thread pool (40 threads). A sync endpoint
    would queue behind the requests when the pod is overloaded, miss the
    probe's timeout and take a pod that still works out of service, pushing
    its load onto the others. The blocking database ping runs on an executor
    of its own: asyncio's default one is shared with the live feed, which
    makes two database calls per open browser for every post event.

    Args:
        usecase: The readiness usecase, injected per request.
        response: Used to set 503 when the database is unreachable.

    Returns:
        HealthResponse: `ok` (200) when ready, `unavailable` (503) otherwise.
    """
    loop = asyncio.get_running_loop()
    if await loop.run_in_executor(_READINESS_EXECUTOR, usecase.execute):
        return HealthResponse(status="ok")
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(status="unavailable")

"""Application entry point for the BELIEF backend.

This module contains the minimal FastAPI app used during local development and
health checks. The project currently exposes a single endpoint used by the
README and CI to confirm that the service is running correctly.
"""

from fastapi import FastAPI

app = FastAPI(
    title="BELIEF Backend",
    version="0.1.0",
    description="Minimal backend service for the BELIEF project.",
)


@app.get("/health")
def health() -> dict[str, str]:
    """Return the service health state.

    Returns:
        dict[str, str]: A JSON payload with the service status.
    """
    return {"status": "ok"}

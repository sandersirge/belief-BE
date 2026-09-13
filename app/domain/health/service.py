"""Domain logic for reporting application health.

This module has no framework dependencies so it can be unit tested in
isolation from FastAPI, HTTP, or any other delivery mechanism.
"""


class HealthService:
    """Provides the current health state of the application."""

    def get_status(self) -> dict[str, str]:
        """Return the current health status.

        Returns:
            dict[str, str]: A payload describing the service health.
        """
        return {"status": "ok"}

"""Usecase: report application health.

Has no framework dependencies so it can be unit tested in isolation from
FastAPI, HTTP, or any other delivery mechanism.
"""


class HealthCheckUsecase:
    """Provides the current health state of the application."""

    def execute(self) -> dict[str, str]:
        """Return the current health status.

        Returns:
            dict[str, str]: A payload describing the service health.
        """
        return {"status": "ok"}

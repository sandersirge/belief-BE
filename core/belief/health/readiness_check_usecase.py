"""Usecase: report whether the application can serve traffic.

Unlike `HealthCheckUsecase` (liveness), readiness depends on PostgreSQL: a pod
whose database is unreachable is taken out of the Service until it recovers,
but is not restarted.

AI assistance: written with Claude (Anthropic, Nov 2026), then reviewed, run
and tested by the developer. See README.md#ai-usage.
"""

from adapter.db.belief.health.readiness_check_adapter import ReadinessCheckAdapter


class ReadinessCheckUsecase:
    """Decides whether the backend is ready to accept requests."""

    def __init__(self, adapter: ReadinessCheckAdapter) -> None:
        """Initialize the usecase with the adapter that checks the database.

        Args:
            adapter: Usecase-specific adapter calling `HealthRepository.ping`.
        """
        self._adapter = adapter

    def execute(self) -> bool:
        """Return whether every dependency needed to serve requests is up.

        Returns:
            bool: True when the database is reachable.
        """
        return self._adapter.database_is_reachable()

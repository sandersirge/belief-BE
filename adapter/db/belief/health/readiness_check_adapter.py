"""Usecase-specific adapter for the readiness check.

Thin wrapper around `HealthRepository.ping`, giving `ReadinessCheckUsecase` a
narrow dependency.

AI assistance: written with Claude (Anthropic, Nov 2026), then reviewed, run
and tested by the developer. See README.md#ai-usage.
"""

from adapter.db.beliefdb.health.repository.health_repository import HealthRepository


class ReadinessCheckAdapter:
    """Calls `HealthRepository.ping` on behalf of `ReadinessCheckUsecase`."""

    def __init__(self, repository: HealthRepository) -> None:
        """Initialize the adapter with the repository it delegates to.

        Args:
            repository: The `HealthRepository` it delegates to.
        """
        self._repository = repository

    def database_is_reachable(self) -> bool:
        """Return whether the database answers a trivial query in time."""
        return self._repository.ping()

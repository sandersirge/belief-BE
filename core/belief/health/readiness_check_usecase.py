"""Usecase: report whether the application can serve traffic.

Unlike `HealthCheckUsecase` (liveness), readiness depends on PostgreSQL: a pod
whose database is unreachable is taken out of the Service until it recovers,
but is not restarted.

Until the schema has been created, the pod is not ready either, so requests
never reach a database without tables. Nor until the live feed's `LISTEN`
connection has come up once, so a pod that started without a database does
not take WebSocket clients that would miss other pods' post events.

AI assistance: written with Claude (Anthropic, Nov 2026), then reviewed, run
and tested by the developer. The schema condition added by Sander Sirge with
Claude Code (Claude Opus 5.5, Dec 2026). See README.md#ai-usage.
"""

from collections.abc import Callable

from adapter.db.belief.health.readiness_check_adapter import ReadinessCheckAdapter


class ReadinessCheckUsecase:
    """Decides whether the backend is ready to accept requests."""

    def __init__(
        self,
        adapter: ReadinessCheckAdapter,
        schema_ready: Callable[[], bool] = lambda: True,
        listener_ready: Callable[[], bool] = lambda: True,
    ) -> None:
        """Initialize the usecase with the adapter that checks the database.

        Args:
            adapter: Usecase-specific adapter calling `HealthRepository.ping`.
            schema_ready: Whether the schema has been created in this process.
            listener_ready: Whether the live feed's listener has connected.
        """
        self._adapter = adapter
        self._schema_ready = schema_ready
        self._listener_ready = listener_ready

    def execute(self) -> bool:
        """Return whether every dependency needed to serve requests is up.

        Returns:
            bool: True when the schema exists, the live feed listens and the
            database is reachable.
        """
        return (
            self._schema_ready()
            and self._listener_ready()
            and self._adapter.database_is_reachable()
        )

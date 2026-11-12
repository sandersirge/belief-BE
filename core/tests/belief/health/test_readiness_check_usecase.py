from unittest.mock import create_autospec

import pytest

from adapter.db.belief.health.readiness_check_adapter import ReadinessCheckAdapter
from adapter.db.beliefdb.health.repository.health_repository import HealthRepository
from core.belief.health.readiness_check_usecase import ReadinessCheckUsecase


@pytest.mark.parametrize("reachable", [True, False])
def test_ready_only_when_the_database_is_reachable(reachable: bool):
    repository = create_autospec(HealthRepository, instance=True)
    repository.ping.return_value = reachable

    assert ReadinessCheckUsecase(ReadinessCheckAdapter(repository)).execute() is (
        reachable
    )

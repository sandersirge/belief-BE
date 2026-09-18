from core.belief.health.health_check_usecase import HealthCheckUsecase


def test_execute_returns_ok():
    usecase = HealthCheckUsecase()
    assert usecase.execute() == {"status": "ok"}

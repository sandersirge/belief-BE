from app.domain.health.service import HealthService


def test_get_status_returns_ok():
    service = HealthService()
    assert service.get_status() == {"status": "ok"}

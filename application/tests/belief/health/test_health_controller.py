# AI assistance: developed by the team: Sander Sirge's changes made with Claude
# (Anthropic) and those by Ralf Andreas Vendel with GitHub Copilot (auto mode, GPT-6)
# assisting, then reviewed and tested by the team. See README.md#ai-usage.
#
from fastapi.testclient import TestClient

from application.belief_application import app

client = TestClient(app)


def test_health_endpoint_returns_ok():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

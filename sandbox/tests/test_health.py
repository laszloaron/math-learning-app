from fastapi.testclient import TestClient

from sandbox.main import app


def test_health_answers_ok() -> None:
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

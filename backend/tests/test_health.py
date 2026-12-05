from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_health_answers_ok() -> None:
    app = create_app(Settings(app_env="development"))
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

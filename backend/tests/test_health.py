"""`GET /api/health`, through the real lifespan (backend.md §7) on a temporary data folder."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_health_runs_the_startup_and_reports_the_sandbox(settings: Settings) -> None:
    # The sandbox URL points at a closed port: the backend is up, the sandbox is not.
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "sandbox": False}
    assert (settings.data_dir / "app.db").is_file()
    assert settings.media_dir.is_dir()

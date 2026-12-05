"""The HTTP layer (docs/sandbox.md §3): status codes, validation, queues, /health, /lesson/api.
No child process is started here: every request fails validation or a static check first."""

import asyncio
import re
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from conftest import golden, step, text_object
from sandbox import main
from sandbox.queues import KindQueue


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(main.app) as test_client:
        yield test_client


def test_health_lists_the_queues(client: TestClient) -> None:
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert set(body["queues"]) == {"render", "python", "latex", "assemble"}
    assert body["queues"]["render"] == {"running": 0, "waiting": 0}


def test_lesson_api(client: TestClient) -> None:
    body = client.get("/lesson/api").json()
    assert re.fullmatch(r"\d+\.\d+\.\d+\+[0-9a-f]{8}", body["lesson_version"])
    for name in ("LessonScene", "place", "VectorOnAxes", "MatrixTransform", "FormulaReveal"):
        assert name in body["api_doc"]


def test_python_static_failure_is_200_ok_false(client: TestClient) -> None:
    response = client.post("/python/run", json={"code": "import os\nANSWER = 1"})
    assert response.status_code == 200
    assert response.json()["ok"] is False
    assert response.json()["error"]["kind"] == "import"


@pytest.mark.parametrize(
    "body",
    [
        {"code": "ANSWER = 1", "timeout_s": 60},
        {"code": "x" * 20_001},
        {"code": "ANSWER = 1", "extra": True},
        {},
    ],
)
def test_python_invalid_request_is_400(client: TestClient, body: dict[str, object]) -> None:
    assert client.post("/python/run", json=body).status_code == 400


def test_latex_limits_are_400(client: TestClient) -> None:
    assert client.post("/manim/render-latex", json={"formulas": ["x" * 501]}).status_code == 400
    assert client.post("/manim/render-latex", json={"formulas": ["x"] * 51}).status_code == 400
    assert client.post("/manim/render-latex", json={"formulas": []}).status_code == 400


def test_render_with_inconsistent_storyboard_is_400(client: TestClient) -> None:
    code, _ = golden("dot_product")
    storyboard = {"scene_index": 0, "start_state": [], "steps": [step(remove=["ghost"])]}
    response = client.post(
        "/manim/render-scene", json={"code": code, "storyboard": storyboard, "quality": "draft"}
    )
    assert response.status_code == 400


def test_render_static_failure_is_200_ok_false(client: TestClient) -> None:
    _, storyboard = golden("dot_product")
    response = client.post(
        "/manim/render-scene",
        json={"code": "import os\n", "storyboard": storyboard, "quality": "draft", "seed": 1},
    )
    assert response.status_code == 200
    error = response.json()["error"]
    assert error["kind"] == "import"


def test_render_step_count_mismatch_is_state(client: TestClient) -> None:
    code, _ = golden("dot_product")
    storyboard = {"scene_index": 0, "start_state": [], "steps": [step(add=[text_object("t")])]}
    response = client.post(
        "/manim/render-scene", json={"code": code, "storyboard": storyboard, "quality": "final"}
    )
    assert response.json()["error"]["kind"] == "state"


def test_assemble_needs_a_manifest(client: TestClient) -> None:
    response = client.post("/video/assemble", files={"scene_0.mp4": b"not a video"})
    assert response.status_code == 400


def test_assemble_missing_file_is_400(client: TestClient) -> None:
    manifest = '{"scenes": [{"video": "scene_0.mp4", "srt": null}]}'
    response = client.post("/video/assemble", data={"manifest": manifest})
    assert response.status_code == 400
    assert "scene_0.mp4" in response.json()["detail"]


async def test_queue_wait_exceeded_raises_busy() -> None:
    queue = KindQueue("render", limit=1, max_wait_s=0.05)
    async with queue.slot():
        assert queue.status() == {"running": 1, "waiting": 0}
        with pytest.raises(main.QueueBusy) as err:
            async with queue.slot():
                pass
    assert err.value.retry_after_s >= 5
    assert queue.status() == {"running": 0, "waiting": 0}


def test_busy_queue_is_503_with_retry_after(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    busy = KindQueue("python", limit=1, max_wait_s=0.05)
    busy._semaphore = asyncio.Semaphore(0)  # every slot is taken
    monkeypatch.setitem(main.queues, "python", busy)
    response = client.post("/python/run", json={"code": "ANSWER = 1"})
    assert response.status_code == 503
    assert int(response.headers["Retry-After"]) >= 5

"""API level (backend.md §6.7, §8): the error body, cookie flags, 202 for long operations,
`needs_clarification`, and **answer secrecy**: no key field name appears in any response of a
test that is not evaluated."""

import json

import httpx

from app.container import AppContainer
from app.domain.enums import TestMode
from tests.builders import MODEL, mc_test, ready_topic, ready_video, settle
from tests.conftest import login, make_user
from tests.fakes import FakeFactory

KEY_FIELDS = {
    "correct_index",
    "distractor_notes",
    "solution_code",
    "answer_value",
    "abs_tol",
    "rel_tol",
    "reference_answer",
    "rubric",
    "objective",
    "is_correct",
    "judge_points",
    "judge_justification",
}


def _keys(value: object) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            found.add(str(key))
            found |= _keys(item)
    elif isinstance(value, list):
        for item in value:
            found |= _keys(item)
    return found


async def test_unauthenticated_error_body(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/topics")
    assert response.status_code == 401
    assert response.json() == {"error": {"kind": "not_authenticated", "message": "Please log in."}}


async def test_login_sets_a_strict_http_only_cookie(
    client: httpx.AsyncClient, container: AppContainer
) -> None:
    await make_user(container, "alice")
    response = await client.post(
        "/api/auth/login", json={"username": "alice", "password": "correct horse battery staple"}
    )
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/" in cookie
    assert "secure" not in cookie  # development only; production sets Secure (§3.0)


async def test_wrong_password_and_unknown_user_look_the_same(
    client: httpx.AsyncClient, container: AppContainer
) -> None:
    await make_user(container, "alice")
    wrong = await client.post("/api/auth/login", json={"username": "alice", "password": "nope"})
    unknown = await client.post("/api/auth/login", json={"username": "bob", "password": "nope"})
    assert wrong.status_code == unknown.status_code
    assert wrong.json() == unknown.json()


async def test_validation_errors_use_the_error_body(
    client: httpx.AsyncClient, container: AppContainer
) -> None:
    await make_user(container, "alice")
    await login(client, "alice")
    response = await client.post("/api/topics", json={"topic": "x" * 5000})
    assert response.status_code == 422
    assert response.json()["error"]["kind"] == "invalid_request"


async def test_vague_topic_needs_clarification(
    client: httpx.AsyncClient, container: AppContainer, fake_factory: FakeFactory
) -> None:
    await make_user(container, "alice")
    await login(client, "alice")
    fake_factory.script.add(
        "explanation.validate",
        {
            "status": "vague",
            "title": None,
            "clarifying_question": "Which part of linear algebra?",
            "suggestions": ["Dot Product", "Matrix Multiplication", "Eigenvalues"],
        },
    )
    response = await client.post(
        "/api/topics", json={"topic": "math", "detail_level": "refresh", "model": MODEL}
    )
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["kind"] == "needs_clarification"
    assert error["question"] == "Which part of linear algebra?"
    assert len(error["suggestions"]) == 3
    topics = await client.get("/api/topics")
    assert topics.json() == []  # nothing stored


async def test_answer_secrecy_until_evaluated(
    client: httpx.AsyncClient, container: AppContainer
) -> None:
    user = await make_user(container, "alice")
    await login(client, "alice")
    topic_id = await ready_topic(container, user.id)
    test_id, questions = await mc_test(container, topic_id, mode=TestMode.PRACTICE)

    responses = [
        await client.get(f"/api/topics/{topic_id}/tests"),
        await client.post(f"/api/tests/{test_id}/open"),
        await client.put(
            f"/api/tests/{test_id}/answers",
            json={"answers": [{"question_id": questions[0], "choice_index": 1}]},
        ),
        await client.post(f"/api/tests/{test_id}/open"),
        await client.get(f"/api/tests/{test_id}/result"),
    ]
    for response in responses:
        body = response.json() if response.content else None
        leaked = _keys(body) & KEY_FIELDS
        assert not leaked, f"{response.request.url}: {leaked}"
    assert responses[-1].status_code == 409

    evaluate = await client.post(f"/api/tests/{test_id}/evaluate")
    assert evaluate.status_code == 202
    await settle(container.runner)
    result = await client.get(f"/api/tests/{test_id}/result")
    assert result.status_code == 200
    assert "correct_index" in _keys(result.json())  # the keys exist only now


async def test_leave_accepts_a_text_plain_beacon(
    client: httpx.AsyncClient, container: AppContainer
) -> None:
    user = await make_user(container, "alice")
    await login(client, "alice")
    topic_id = await ready_topic(container, user.id)
    test_id, questions = await mc_test(container, topic_id)
    await client.post(f"/api/tests/{test_id}/open")
    body = json.dumps({"answers": [{"question_id": questions[1], "choice_index": 2}]})
    response = await client.post(
        f"/api/tests/{test_id}/leave", content=body, headers={"content-type": "text/plain"}
    )
    assert response.status_code == 204
    taking = await client.post(f"/api/tests/{test_id}/open")
    assert {"question_id": questions[1], "choice_index": 2, "text": None} in taking.json()[
        "answers"
    ]


async def test_held_answer_is_never_returned(
    client: httpx.AsyncClient, container: AppContainer, fake_factory: FakeFactory
) -> None:
    user = await make_user(container, "alice")
    await login(client, "alice")
    topic_id = await ready_topic(container, user.id)
    fake_factory.script.add("chat.answer", "HELD ANSWER TEXT").add(
        "chat.extract", {"prerequisites": [{"title": "Norm", "reason": "used"}]}
    )
    response = await client.post(
        f"/api/topics/{topic_id}/chat/messages", json={"text": "Why?", "model": MODEL}
    )
    assert response.status_code == 202
    await settle(container.runner)
    chat = await client.get(f"/api/topics/{topic_id}/chat")
    assert "HELD ANSWER TEXT" not in chat.text


async def test_the_media_urls_of_a_ready_video_are_served(
    client: httpx.AsyncClient, container: AppContainer
) -> None:
    # Joint run, item 5: `subtitles_url` used the file name (`video.srt`), which the media
    # route refuses (`subtitles.srt`): the player's subtitles failed with 422.
    user = await make_user(container, "alice")
    await login(client, "alice")
    topic_id = await ready_topic(container, user.id)
    await ready_video(container, topic_id)
    (video,) = (await client.get(f"/api/topics/{topic_id}/videos")).json()
    for url in (video["url"], video["subtitles_url"]):
        response = await client.get(url)
        assert response.status_code == 200, url
    ranged = await client.get(video["url"], headers={"Range": "bytes=0-3"})
    assert ranged.status_code == 206 and ranged.content == b"fake"


async def test_settings_list_the_enabled_providers(
    client: httpx.AsyncClient, container: AppContainer
) -> None:
    # The settings' key form offers these (US-43); the dev shim only with ENABLE_DEV_SHIM.
    await make_user(container)
    await login(client, "alice")
    settings = (await client.get("/api/me/settings")).json()
    expected = [
        {"id": p.id, "label": p.label or p.id} for p in container.catalog.providers.values()
    ]
    assert settings["providers"] == expected
    assert {"id": "openai", "label": "OpenAI"} in settings["providers"]
    shim = {"id": "claude-shim", "label": "Claude (dev shim)"}
    assert (shim in settings["providers"]) == container.settings.enable_dev_shim

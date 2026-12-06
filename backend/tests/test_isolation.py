"""Isolation (backend.md §8, B10), generated from the OpenAPI route list, so a new endpoint is
covered without writing a new test:

- every route except `auth` and `health` answers 401 without a session;
- every route with an object ID answers 404 when another learner asks for the owner's object;
- the SSE stream sends no event of another learner.

A new route with a request body needs an entry in `BODIES`, and a new path parameter one in the
`ids` mapping; otherwise this test fails and says so.
"""

import asyncio
import re
from typing import Any

import httpx
import pytest

from app.container import AppContainer
from app.db.models import ChatMessage, ChatSession
from app.domain.enums import ChatKind, ChatRole, ChatStatus, TestStatus
from app.events.bus import topic_updated
from app.main import create_app
from tests.builders import MODEL, mc_test, ready_topic, ready_video
from tests.conftest import login, make_user

PUBLIC_PREFIXES = ("/api/auth/", "/api/health")

BODIES: dict[str, dict[str, Any]] = {
    "TopicCreateIn": {"topic": "Gradient", "detail_level": "refresh", "model": MODEL},
    "TopicRenameIn": {"title": "Renamed"},
    "PrerequisiteKnownIn": {"known": True},
    "VideoCreateIn": {"model": MODEL},
    "TestCreateIn": {
        "question_types": ["multiple_choice"],
        "mode": "practice",
        "difficulty": "easy",
        "model": MODEL,
    },
    "AnswersIn": {"answers": []},
    "ExplainIn": {"model": MODEL},
    "AskIn": {"text": "Why?", "model": MODEL},
    "ApiKeyIn": {"provider": "openai", "key": "sk-test"},
    "SettingsIn": {},
    "DeleteAccountIn": {"password": "x"},
    "RegisterIn": {"invite_code": "x", "username": "x", "password": "x"},
    "LoginIn": {"username": "x", "password": "x"},
}


def _routes() -> list[tuple[str, str, str | None]]:
    """(method, path, request schema name) for every operation."""
    schema = create_app().openapi()
    routes: list[tuple[str, str, str | None]] = []
    for path, operations in schema["paths"].items():
        for method, operation in operations.items():
            ref = (
                operation.get("requestBody", {})
                .get("content", {})
                .get("application/json", {})
                .get("schema", {})
            )
            name = None
            if "$ref" in ref:
                name = ref["$ref"].rsplit("/", 1)[-1]
            elif "anyOf" in ref:  # an optional body
                name = next(
                    (r["$ref"].rsplit("/", 1)[-1] for r in ref["anyOf"] if "$ref" in r), None
                )
            routes.append((method.upper(), path, name))
    return routes


ROUTES = _routes()


def _body(name: str | None) -> dict[str, Any] | None:
    if name is None:
        return None
    assert name in BODIES, f"add an example body for {name} to BODIES"
    return BODIES[name]


@pytest.mark.parametrize(("method", "path", "body"), ROUTES)
async def test_requires_a_session(
    client: httpx.AsyncClient, method: str, path: str, body: str | None
) -> None:
    if path.startswith(PUBLIC_PREFIXES):
        return
    url = path
    for param in re.findall(r"\{([^}]+)\}", path):
        url = url.replace(f"{{{param}}}", "video.mp4" if param == "name" else "1")
    response = await client.request(method, url, json=_body(body))
    assert response.status_code == 401, f"{method} {path}: {response.status_code}"


async def _owner_objects(container: AppContainer) -> dict[str, int | str]:
    owner = await make_user(container, "owner")
    topic_id = await ready_topic(container, owner.id)
    test_id, questions = await mc_test(container, topic_id, status=TestStatus.EVALUATED)
    video_id = await ready_video(container, topic_id)
    async with container.uow.write() as w:
        session = ChatSession(topic_id=topic_id)
        w.chat.add(session)
        await w.flush()
        message = ChatMessage(
            session_id=session.id,
            role=ChatRole.USER,
            kind=ChatKind.QUESTION,
            status=ChatStatus.FAILED,
            content="Why?",
            model=MODEL,
        )
        w.chat.add(message)
        await w.flush()
        message_id = message.id
        await w.commit()
    async with container.uow.read() as r:
        prerequisite = (await r.topics.prerequisites(owner.id, topic_id))[0].id
    return {
        "topic_id": topic_id,
        "pid": prerequisite,
        "test_id": test_id,
        "question_id": questions[0],
        "video_id": video_id,
        "message_id": message_id,
        "name": "video.mp4",
    }


async def test_another_learner_gets_404_for_every_object(
    client: httpx.AsyncClient, container: AppContainer
) -> None:
    ids = await _owner_objects(container)
    await make_user(container, "intruder")
    await login(client, "intruder")
    checked = 0
    for method, path, body in ROUTES:
        params = re.findall(r"\{([^}]+)\}", path)
        if not params or path.startswith(PUBLIC_PREFIXES):
            continue
        url = path
        for param in params:
            assert param in ids, f"add an owner object for {{{param}}} ({path})"
            url = url.replace(f"{{{param}}}", str(ids[param]))
        response = await client.request(method, url, json=_body(body))
        assert response.status_code == 404, f"{method} {path}: {response.status_code}"
        checked += 1
    assert checked >= 25


async def test_lists_show_only_own_objects(
    client: httpx.AsyncClient, container: AppContainer
) -> None:
    await _owner_objects(container)
    await make_user(container, "intruder")
    await login(client, "intruder")
    assert (await client.get("/api/topics")).json() == []


async def test_sse_sends_only_own_events(container: AppContainer) -> None:
    owner = await make_user(container, "owner")
    other = await make_user(container, "other")
    stream = container.bus.subscribe(other.id)
    pending = asyncio.ensure_future(stream.__anext__())
    await asyncio.sleep(0)
    container.bus.publish(topic_updated(owner.id, 1))
    await asyncio.sleep(0.05)
    assert not pending.done()
    container.bus.publish(topic_updated(other.id, 2))
    event = await asyncio.wait_for(pending, 1)
    assert event.public() == {"type": "topic.updated", "id": 2}

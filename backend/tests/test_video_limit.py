"""Video limit (backend.md §3.3, §8): one active video per learner. Two parallel requests on
different topics, a US-11 setup request, *Retry* while another video is active. The jobs are not
started here (only the rule is under test)."""

import asyncio

import pytest

from app.container import AppContainer
from app.db.models import Video
from app.domain.enums import DetailLevel, VideoStatus
from app.domain.errors import Conflict
from app.services.topics import VideoRequest
from tests.builders import MODEL, ready_topic
from tests.conftest import make_user
from tests.fakes import FakeFactory


@pytest.fixture(autouse=True)
def _no_jobs(container: AppContainer, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(container.runner, "submit", lambda *_args: None)


async def test_parallel_requests_allow_one(container: AppContainer) -> None:
    user = await make_user(container)
    first = await ready_topic(container, user.id, "Dot Product")
    second = await ready_topic(container, user.id, "Gradient")
    results = await asyncio.gather(
        container.videos.request(user.id, first, None, MODEL),
        container.videos.request(user.id, second, None, MODEL),
        return_exceptions=True,
    )
    assert sum(isinstance(r, Conflict) for r in results) == 1
    conflict = next(r for r in results if isinstance(r, Conflict))
    assert "Dot Product" in conflict.message or "Gradient" in conflict.message


async def test_other_learners_are_independent(container: AppContainer) -> None:
    a = await make_user(container, "a")
    b = await make_user(container, "b")
    await container.videos.request(a.id, await ready_topic(container, a.id), None, MODEL)
    await container.videos.request(b.id, await ready_topic(container, b.id), None, MODEL)


async def test_retry_is_refused_while_another_is_active(container: AppContainer) -> None:
    user = await make_user(container)
    failed_topic = await ready_topic(container, user.id, "Dot Product")
    async with container.uow.write() as w:
        failed = Video(topic_id=failed_topic, status=VideoStatus.FAILED, model=MODEL)
        w.videos.add(failed)
        await w.commit()
        failed_id = failed.id
    await container.videos.request(
        user.id, await ready_topic(container, user.id, "Gradient"), None, MODEL
    )
    with pytest.raises(Conflict):
        await container.videos.retry(user.id, failed_id)


async def test_setup_request_counts_as_active(
    container: AppContainer, fake_factory: FakeFactory
) -> None:
    user = await make_user(container)
    await container.videos.request(user.id, await ready_topic(container, user.id), None, MODEL)
    fake_factory.script.add(  # stage 0 says `ok`
        "explanation.validate",
        {"status": "ok", "title": "Gradient", "clarifying_question": None, "suggestions": []},
    )
    with pytest.raises(Conflict):
        await container.topics.create(
            user.id,
            topic_text="Gradient",
            detail_level=DetailLevel.REFRESH,
            user_prompt=None,
            model=MODEL,
            video=VideoRequest(prompt=None, model=MODEL),
        )

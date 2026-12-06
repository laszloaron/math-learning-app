"""LLM status (architecture.md §5; backend.md §8): automatic re-check after `rate_limited` while
the learner has a page open; *Check again*; a check doesn't clear `quota_exceeded`.
Fake sleep: the re-check loop runs without waiting."""

import asyncio

import pytest

from app.container import AppContainer
from app.domain.enums import KeyStatus, LLMStatus
from app.events.bus import EventBus
from app.llm.errors import LLMUnreachable
from app.llm.status import LLMStatusTracker
from tests.conftest import make_user
from tests.fakes import FakeFactory

USER = 1


class Clock:
    """`sleep` that returns at once and records the delays."""

    def __init__(self) -> None:
        self.delays: list[float] = []

    async def sleep(self, delay: float) -> None:
        self.delays.append(delay)
        await asyncio.sleep(0)


async def _drain() -> None:
    for _ in range(20):
        await asyncio.sleep(0)


async def test_recheck_after_rate_limit_while_connected() -> None:
    bus = EventBus()
    clock = Clock()
    tracker = LLMStatusTracker(bus, sleep=clock.sleep)
    answers = [LLMStatus.RATE_LIMITED, LLMStatus.CONNECTED]

    async def check(_user: int) -> LLMStatus:
        return answers.pop(0)

    async def persist(_user: int, _status: KeyStatus) -> None:
        return None

    tracker.wire(check, persist)
    tracker.load({USER: KeyStatus.VALID})
    events = bus.subscribe(USER)
    first = asyncio.ensure_future(events.__anext__())  # one open page
    await _drain()
    await tracker.report(USER, LLMStatus.RATE_LIMITED)
    await _drain()
    assert tracker.get(USER) == LLMStatus.CONNECTED
    assert clock.delays[:2] == [30.0, 60.0]
    first.cancel()
    await tracker.shutdown()


async def test_no_recheck_without_an_open_page() -> None:
    bus = EventBus()
    clock = Clock()
    tracker = LLMStatusTracker(bus, sleep=clock.sleep)
    calls = 0

    async def check(_user: int) -> LLMStatus:
        nonlocal calls
        calls += 1
        return LLMStatus.CONNECTED

    async def persist(_user: int, _status: KeyStatus) -> None:
        return None

    tracker.wire(check, persist)
    tracker.load({USER: KeyStatus.VALID})
    await tracker.report(USER, LLMStatus.PROVIDER_UNREACHABLE)
    await _drain()
    assert calls == 0
    assert tracker.get(USER) == LLMStatus.PROVIDER_UNREACHABLE


async def test_a_check_does_not_clear_quota_exceeded() -> None:
    tracker = LLMStatusTracker(EventBus())
    tracker.load({USER: KeyStatus.QUOTA_EXCEEDED})
    await tracker.report(USER, LLMStatus.CONNECTED, source="check")
    assert tracker.get(USER) == LLMStatus.QUOTA_EXCEEDED
    # A successful real call does clear it.
    await tracker.report(USER, LLMStatus.CONNECTED, source="call")
    assert tracker.get(USER) == LLMStatus.CONNECTED


async def test_deleted_key_is_not_brought_back_by_a_late_call() -> None:
    tracker = LLMStatusTracker(EventBus())
    tracker.load({USER: KeyStatus.VALID})
    tracker.forget(USER)
    await tracker.report(USER, LLMStatus.CONNECTED)
    assert tracker.get(USER) == LLMStatus.NO_KEY


async def test_status_changes_are_published_to_the_owner_only() -> None:
    bus = EventBus()
    tracker = LLMStatusTracker(bus)
    tracker.load({USER: KeyStatus.VALID, 2: KeyStatus.VALID})
    mine = bus.subscribe(USER)
    theirs = bus.subscribe(2)
    pending_mine = asyncio.ensure_future(mine.__anext__())
    pending_theirs = asyncio.ensure_future(theirs.__anext__())
    await _drain()
    await tracker.report(USER, LLMStatus.KEY_INVALID)
    await _drain()
    event = pending_mine.result()
    assert event.public() == {"type": "llm.status", "status": "key_invalid"}
    assert not pending_theirs.done()
    pending_theirs.cancel()


async def test_a_failed_model_list_reaches_the_status(
    container: AppContainer, fake_factory: FakeFactory
) -> None:
    # Joint run, item 5: a video request failed with 503 in the model check, but the status
    # stayed `connected` (the model list didn't report to the tracker).
    user = await make_user(container)
    container.tracker.load({user.id: KeyStatus.VALID})
    fake_factory.list_error = LLMUnreachable()
    with pytest.raises(LLMUnreachable):
        await container.models.check_model(user.id, "gpt-5-mini")
    assert container.tracker.get(user.id) == LLMStatus.PROVIDER_UNREACHABLE
    fake_factory.list_error = None
    await container.models.check_model(user.id, "gpt-5-mini")
    assert container.tracker.get(user.id) == LLMStatus.CONNECTED

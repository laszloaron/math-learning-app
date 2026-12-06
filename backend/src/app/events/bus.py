"""In-process event bus feeding the SSE stream (docs/backend.md §6.3, architecture.md §6).

- Events carry IDs, not data, and an internal `user_id`; each subscriber gets only its own
  learner's events (`llm.status` included).
- One bounded queue per subscriber. A subscriber whose queue is full is dropped (the browser
  reconnects and refetches) instead of slowing the publisher.
"""

import asyncio
import contextlib
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any

QUEUE_SIZE = 256


@dataclass(frozen=True)
class Event:
    type: str
    user_id: int
    data: dict[str, Any] = field(default_factory=dict)

    def public(self) -> dict[str, Any]:
        """What the browser gets: the type and the IDs, never the user_id."""
        return {"type": self.type, **self.data}


def topic_updated(user_id: int, topic_id: int) -> Event:
    return Event("topic.updated", user_id, {"id": topic_id})


def topic_deleted(user_id: int, topic_id: int) -> Event:
    return Event("topic.deleted", user_id, {"id": topic_id})


def video_updated(user_id: int, video_id: int, topic_id: int) -> Event:
    return Event("video.updated", user_id, {"id": video_id, "topic_id": topic_id})


def test_updated(user_id: int, test_id: int, topic_id: int) -> Event:
    return Event("test.updated", user_id, {"id": test_id, "topic_id": topic_id})


test_updated.__test__ = False  # type: ignore[attr-defined]  # not a pytest test


def chat_updated(user_id: int, topic_id: int) -> Event:
    return Event("chat.updated", user_id, {"topic_id": topic_id})


def llm_status(user_id: int, status: str) -> Event:
    return Event("llm.status", user_id, {"status": status})


class _Subscriber:
    def __init__(self, user_id: int) -> None:
        self.user_id = user_id
        self.queue: asyncio.Queue[Event | None] = asyncio.Queue(QUEUE_SIZE)
        self.dropped = False


class EventBus:
    def __init__(self) -> None:
        self._subscribers: set[_Subscriber] = set()
        self._listeners: list[Callable[[int, int], None]] = []

    def publish(self, event: Event) -> None:
        for sub in list(self._subscribers):
            if sub.user_id != event.user_id or sub.dropped:
                continue
            try:
                sub.queue.put_nowait(event)
            except asyncio.QueueFull:
                sub.dropped = True
                self._subscribers.discard(sub)
                with contextlib.suppress(asyncio.QueueFull):
                    sub.queue.get_nowait()
                    sub.queue.put_nowait(None)  # wakes the reader, which ends the stream

    def connections(self, user_id: int) -> int:
        return sum(1 for s in self._subscribers if s.user_id == user_id)

    def on_connections_changed(self, listener: Callable[[int, int], None]) -> None:
        """`listener(user_id, open_connections)`; the LLM status re-check uses it."""
        self._listeners.append(listener)

    async def subscribe(self, user_id: int) -> AsyncIterator[Event]:
        sub = _Subscriber(user_id)
        self._subscribers.add(sub)
        self._notify(user_id)
        try:
            while True:
                event = await sub.queue.get()
                if event is None:
                    return
                yield event
        finally:
            self._subscribers.discard(sub)
            self._notify(user_id)

    def _notify(self, user_id: int) -> None:
        count = self.connections(user_id)
        for listener in self._listeners:
            listener(user_id, count)

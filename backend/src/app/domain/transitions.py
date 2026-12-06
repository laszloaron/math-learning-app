"""Allowed status transitions per resource (docs/backend.md §6.6). Services check every status
change here; an illegal one raises `InvalidState` (409)."""

from enum import StrEnum

from app.domain.enums import (
    ChatStatus,
    JobStatus,
    SceneStatus,
    TestStatus,
    TopicStatus,
    VideoStatus,
)
from app.domain.errors import InvalidState

_TOPIC: dict[StrEnum, set[StrEnum]] = {
    TopicStatus.GENERATING: {TopicStatus.READY, TopicStatus.FAILED},
    TopicStatus.FAILED: {TopicStatus.GENERATING},  # retry (US-38)
    TopicStatus.READY: set(),  # written once, never regenerated (US-18)
}

_VIDEO: dict[StrEnum, set[StrEnum]] = {
    VideoStatus.QUEUED: {VideoStatus.GENERATING, VideoStatus.FAILED},
    VideoStatus.GENERATING: {VideoStatus.READY, VideoStatus.FAILED},
    VideoStatus.FAILED: {VideoStatus.GENERATING, VideoStatus.QUEUED},  # retry
    VideoStatus.READY: set(),
}

_SCENE: dict[StrEnum, set[StrEnum]] = {
    SceneStatus.PLANNED: {SceneStatus.DESCRIBED, SceneStatus.FAILED},
    SceneStatus.DESCRIBED: {SceneStatus.CODED, SceneStatus.FAILED},
    SceneStatus.CODED: {SceneStatus.RENDERED, SceneStatus.FAILED, SceneStatus.CODED},
    SceneStatus.FAILED: {SceneStatus.DESCRIBED, SceneStatus.CODED},  # retry keeps the storyboard
    SceneStatus.RENDERED: set(),
}

_TEST: dict[StrEnum, set[StrEnum]] = {
    TestStatus.GENERATING: {TestStatus.NOT_STARTED, TestStatus.GENERATION_FAILED},
    TestStatus.GENERATION_FAILED: {TestStatus.GENERATING},
    TestStatus.NOT_STARTED: {TestStatus.IN_PROGRESS},
    TestStatus.IN_PROGRESS: {TestStatus.EVALUATING},
    TestStatus.EVALUATING: {TestStatus.EVALUATED, TestStatus.EVALUATION_FAILED},
    TestStatus.EVALUATION_FAILED: {TestStatus.EVALUATING},
    TestStatus.EVALUATED: set(),  # a test can't be retaken (US-30)
}

_CHAT_LEARNER: dict[StrEnum, set[StrEnum]] = {
    ChatStatus.PENDING: {ChatStatus.WAITING, ChatStatus.ANSWERED, ChatStatus.FAILED},
    ChatStatus.WAITING: {ChatStatus.ANSWERED},
    ChatStatus.FAILED: {ChatStatus.PENDING},  # retry in place
    ChatStatus.ANSWERED: set(),
}

_CHAT_ANSWER: dict[StrEnum, set[StrEnum]] = {
    ChatStatus.HELD: {ChatStatus.VISIBLE},
    ChatStatus.VISIBLE: set(),
}

_JOB: dict[StrEnum, set[StrEnum]] = {
    JobStatus.QUEUED: {JobStatus.RUNNING, JobStatus.CANCELLED, JobStatus.FAILED},
    JobStatus.RUNNING: {JobStatus.SUCCEEDED, JobStatus.FAILED, JobStatus.CANCELLED},
    JobStatus.FAILED: {JobStatus.QUEUED},  # retry re-queues the same row (backend.md §3.7)
    JobStatus.CANCELLED: {JobStatus.QUEUED},
    JobStatus.SUCCEEDED: set(),
}

_TABLES: dict[str, dict[StrEnum, set[StrEnum]]] = {
    "topic": _TOPIC,
    "video": _VIDEO,
    "scene": _SCENE,
    "test": _TEST,
    "chat_question": _CHAT_LEARNER,
    "chat_answer": _CHAT_ANSWER,
    "job": _JOB,
}


def can_move(resource: str, current: StrEnum | str, new: StrEnum | str) -> bool:
    table = _TABLES[resource]
    allowed = {str(s) for s in table.get(_lookup(table, current), set())}
    return str(new) in allowed


def check(resource: str, current: StrEnum | str, new: StrEnum | str) -> None:
    if not can_move(resource, current, new):
        raise InvalidState(f"A {resource.replace('_', ' ')} can't go from {current} to {new}.")


def _lookup(table: dict[StrEnum, set[StrEnum]], value: StrEnum | str) -> StrEnum:
    for key in table:
        if str(key) == str(value):
            return key
    raise InvalidState(f"Unknown status {value}.")

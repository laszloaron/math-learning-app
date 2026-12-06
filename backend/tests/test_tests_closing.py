"""Tests closing (backend.md §6.6, §8): `open` sets `in_progress` in both modes; `leave` for
practice and exam; an exam is evaluated after a missing heartbeat (fake clock for the watcher);
reopening an abandoned exam is a 409 and evaluates it. Multiple-choice grading is code, so these
need no LLM."""

from datetime import timedelta

import pytest

from app.container import AppContainer
from app.db.models import utcnow
from app.domain.enums import TestMode, TestStatus
from app.domain.errors import Conflict
from app.services.exam_watch import ExamWatcher
from app.services.tests import AnswerUpdate
from tests.builders import mc_test, ready_topic, settle
from tests.conftest import make_user


async def _status(container: AppContainer, user_id: int, test_id: int) -> str:
    return (await container.tests.item(user_id, test_id)).summary.status


@pytest.mark.parametrize("mode", [TestMode.PRACTICE, TestMode.EXAM])
async def test_open_sets_in_progress(container: AppContainer, mode: TestMode) -> None:
    user = await make_user(container)
    topic_id = await ready_topic(container, user.id)
    test_id, _ = await mc_test(container, topic_id, mode=mode)
    taking = await container.tests.open(user.id, test_id)
    assert taking.status == TestStatus.IN_PROGRESS
    assert await _status(container, user.id, test_id) == TestStatus.IN_PROGRESS


async def test_practice_leave_keeps_it_in_progress(container: AppContainer) -> None:
    user = await make_user(container)
    topic_id = await ready_topic(container, user.id)
    test_id, questions = await mc_test(container, topic_id)
    await container.tests.open(user.id, test_id)
    await container.tests.leave(user.id, test_id, [AnswerUpdate(questions[0], choice_index=2)])
    assert await _status(container, user.id, test_id) == TestStatus.IN_PROGRESS
    again = await container.tests.open(user.id, test_id)  # *Continue*
    assert again.answers[questions[0]].choice_index == 2


async def test_exam_leave_evaluates(container: AppContainer) -> None:
    user = await make_user(container)
    topic_id = await ready_topic(container, user.id)
    test_id, questions = await mc_test(container, topic_id, mode=TestMode.EXAM)
    await container.tests.open(user.id, test_id)
    updates = [AnswerUpdate(q, choice_index=2) for q in questions[:3]]
    await container.tests.leave(user.id, test_id, updates)
    await settle(container.runner)
    assert await _status(container, user.id, test_id) == TestStatus.EVALUATED
    result = await container.tests.result(user.id, test_id)
    assert result.score == 3


async def test_reopening_a_left_exam_is_refused_and_evaluates(container: AppContainer) -> None:
    user = await make_user(container)
    topic_id = await ready_topic(container, user.id)
    test_id, _ = await mc_test(container, topic_id, mode=TestMode.EXAM)
    await container.tests.open(user.id, test_id)
    with pytest.raises(Conflict):
        await container.tests.open(user.id, test_id)
    await settle(container.runner)
    assert await _status(container, user.id, test_id) == TestStatus.EVALUATED


async def test_watcher_evaluates_an_exam_without_heartbeat(container: AppContainer) -> None:
    user = await make_user(container)
    topic_id = await ready_topic(container, user.id)
    exam_id, _ = await mc_test(container, topic_id, mode=TestMode.EXAM)
    practice_id, _ = await mc_test(container, topic_id)
    await container.tests.open(user.id, exam_id)
    await container.tests.open(user.id, practice_id)
    await container.tests.heartbeat(user.id, exam_id)

    now = utcnow()
    watcher = ExamWatcher(container.tests, now=lambda: now + timedelta(seconds=30))
    assert await watcher.run_once() == 0  # a heartbeat 30 s ago is fine

    watcher = ExamWatcher(container.tests, now=lambda: now + timedelta(seconds=61))
    assert await watcher.run_once() == 1
    await settle(container.runner)
    assert await _status(container, user.id, exam_id) == TestStatus.EVALUATED
    # Practice tests need no fallback: their answers are saved anyway.
    assert await _status(container, user.id, practice_id) == TestStatus.IN_PROGRESS


async def test_result_only_after_evaluation(container: AppContainer) -> None:
    user = await make_user(container)
    topic_id = await ready_topic(container, user.id)
    test_id, _ = await mc_test(container, topic_id)
    await container.tests.open(user.id, test_id)
    with pytest.raises(Exception) as excinfo:
        await container.tests.result(user.id, test_id)
    assert getattr(excinfo.value, "status_code", None) == 409

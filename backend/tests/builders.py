"""Rows for service and API tests, inserted directly (the explanation pipeline is tested on its
own; these tests start from a topic whose explanation is ready and shown)."""

import asyncio

from app.container import AppContainer
from app.db.models import Prerequisite, Test, TestQuestion, Topic, Video
from app.domain.enums import (
    DetailLevel,
    Difficulty,
    QuestionType,
    TestMode,
    TestStatus,
    TopicStatus,
    VideoStatus,
)
from app.domain.titles import match_key
from app.jobs.runner import JobRunner
from tests.lessons import refresh_lesson

MODEL = "gpt-5-mini"


async def ready_topic(container: AppContainer, user_id: int, title: str = "Dot Product") -> int:
    async with container.uow.write() as w:
        topic = Topic(
            user_id=user_id,
            title=title,
            match_key=match_key(title),
            detail_level=DetailLevel.REFRESH,
            status=TopicStatus.READY,
            explanation_md=refresh_lesson(),
            explanation_unlocked=True,
            model=MODEL,
        )
        w.topics.add(topic)
        await w.flush()
        w.topics.add_prerequisite(
            Prerequisite(topic_id=topic.id, position=0, title="Vector", match_key="vector")
        )
        await w.commit()
        return topic.id


async def mc_test(
    container: AppContainer,
    topic_id: int,
    *,
    mode: TestMode = TestMode.PRACTICE,
    status: TestStatus = TestStatus.NOT_STARTED,
) -> tuple[int, list[int]]:
    """A test with 5 multiple-choice questions; option 2 is always right."""
    async with container.uow.write() as w:
        test = Test(
            topic_id=topic_id,
            mode=mode,
            difficulty=Difficulty.EASY,
            question_types=[QuestionType.MULTIPLE_CHOICE],
            status=status,
            model=MODEL,
        )
        w.tests.add(test)
        await w.flush()
        questions = []
        for position in range(5):
            question = TestQuestion(
                test_id=test.id,
                position=position,
                type=QuestionType.MULTIPLE_CHOICE,
                objective="Compute a dot product",
                stem=f"Question {position}?",
                options=["a", "b", "c", "d"],
                correct_index=2,
                distractor_notes=["n", "n", "", "n"],
            )
            w.tests.add_question(question)
            questions.append(question)
        await w.flush()
        ids = (test.id, [q.id for q in questions])
        await w.commit()
        return ids


async def ready_video(container: AppContainer, topic_id: int) -> int:
    async with container.uow.write() as w:
        video = Video(topic_id=topic_id, status=VideoStatus.READY, model=MODEL)
        w.videos.add(video)
        await w.flush()
        video_id = video.id
        await w.commit()
    path = await container.media.write_file(video_id, "video.mp4", b"fake-mp4")
    srt = await container.media.write_file(
        video_id, "video.srt", b"1\n00:00:00,000 --> 00:00:01,000\nHi\n"
    )
    async with container.uow.write() as w:
        row = await w.videos.get_for_job(video_id)
        assert row is not None
        row.file_path = path
        row.srt_path = srt
        await w.commit()
    return video_id


async def settle(runner: JobRunner) -> None:
    """Wait until no job runs (the runner's tasks finish on their own with the fakes)."""
    for _ in range(1000):
        if runner.active_count == 0:
            return
        await asyncio.sleep(0.01)
    raise AssertionError("jobs did not finish")

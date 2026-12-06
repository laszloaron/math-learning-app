"""Database level (backend.md §8): migrations, `CHECK`s, cascades, partial unique indexes,
views. On a temporary SQLite file migrated with Alembic."""

import pytest
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError

from app.db.database import Database
from app.db.models import (
    ChatMessage,
    ChatSession,
    Job,
    Prerequisite,
    Test,
    TestQuestion,
    Topic,
    User,
)
from app.db.uow import UnitOfWorkFactory
from app.db.views import PrerequisiteView, TestQuestionPublic
from app.domain.enums import (
    ChatKind,
    ChatRole,
    ChatStatus,
    DetailLevel,
    Difficulty,
    JobKind,
    JobStatus,
    QuestionType,
    TestMode,
    TestStatus,
    TopicStatus,
)

KEY_COLUMNS = {
    "correct_index",
    "distractor_notes",
    "solution_code",
    "answer_value",
    "decimals",
    "abs_tol",
    "rel_tol",
    "reference_answer",
    "rubric",
    "objective",
}


async def _user_and_topic(uow: UnitOfWorkFactory, name: str = "u") -> tuple[int, int]:
    async with uow.write() as w:
        user = User(username=name, username_key=name, password_hash="x")
        w.users.add(user)
        await w.flush()
        topic = Topic(
            user_id=user.id,
            title="Dot Product",
            match_key="dot product",
            detail_level=DetailLevel.REFRESH,
            status=TopicStatus.GENERATING,
            model="gpt-5-mini",
        )
        w.topics.add(topic)
        await w.flush()
        ids = (user.id, topic.id)
        await w.commit()
    return ids


async def test_migration_creates_tables_and_views(db: Database) -> None:
    async with db.engine.connect() as conn:
        tables = set(await conn.run_sync(lambda c: inspect(c).get_table_names()))
        views = set(await conn.run_sync(lambda c: inspect(c).get_view_names()))
    assert {"users", "topics", "prerequisites", "videos", "tests", "jobs", "llm_calls"} <= tables
    assert {
        "v_topic_summary",
        "v_prerequisite",
        "v_topic_lineage",
        "v_test_summary",
        "v_test_question_public",
        "v_chat_skipped_concept",
        "v_topic_incoming_link",
        "v_llm_usage",
    } <= views


async def test_public_question_view_has_no_key_column(db: Database) -> None:
    async with db.engine.connect() as conn:
        rows = (await conn.execute(text("PRAGMA table_info(v_test_question_public)"))).all()
    columns = {row[1] for row in rows}
    assert columns == {"id", "test_id", "position", "type", "stem", "options"}
    assert not columns & KEY_COLUMNS
    assert set(TestQuestionPublic.__table__.columns.keys()) == columns


async def test_one_explanation_job_per_topic(uow: UnitOfWorkFactory) -> None:
    _, topic_id = await _user_and_topic(uow)
    async with uow.write() as w:
        w.jobs.add(Job(kind=JobKind.EXPLANATION, topic_id=topic_id, status=JobStatus.QUEUED))
        await w.commit()
    with pytest.raises(IntegrityError):
        async with uow.write() as w:
            w.jobs.add(Job(kind=JobKind.EXPLANATION, topic_id=topic_id, status=JobStatus.QUEUED))
            await w.commit()


async def test_job_target_check(uow: UnitOfWorkFactory) -> None:
    _, topic_id = await _user_and_topic(uow)
    with pytest.raises(IntegrityError):
        async with uow.write() as w:  # a video job without a video
            w.jobs.add(Job(kind=JobKind.VIDEO, topic_id=topic_id, status=JobStatus.QUEUED))
            await w.commit()


async def test_chat_kind_status_check(uow: UnitOfWorkFactory) -> None:
    _, topic_id = await _user_and_topic(uow)
    async with uow.write() as w:
        session = ChatSession(topic_id=topic_id)
        w.chat.add(session)
        await w.commit()
        session_id = session.id
    with pytest.raises(IntegrityError):
        async with uow.write() as w:  # an answer can't be `pending`
            w.chat.add(
                ChatMessage(
                    session_id=session_id,
                    role=ChatRole.ASSISTANT,
                    kind=ChatKind.ANSWER,
                    status=ChatStatus.PENDING,
                    content="x",
                )
            )
            await w.commit()


async def test_deleting_a_topic_cascades(uow: UnitOfWorkFactory) -> None:
    _, topic_id = await _user_and_topic(uow)
    async with uow.write() as w:
        test = Test(
            topic_id=topic_id,
            mode=TestMode.PRACTICE,
            difficulty=Difficulty.EASY,
            question_types=["multiple_choice"],
            status=TestStatus.NOT_STARTED,
            model="m",
        )
        w.tests.add(test)
        await w.flush()
        w.tests.add_question(
            TestQuestion(
                test_id=test.id,
                position=0,
                type=QuestionType.MULTIPLE_CHOICE,
                objective="o",
                stem="s",
                options=["a", "b", "c", "d"],
                correct_index=0,
            )
        )
        w.jobs.add(
            Job(kind=JobKind.TEST_GENERATION, topic_id=topic_id, test_id=test.id, status="queued")
        )
        await w.commit()
    async with uow.write() as w:
        topic = await w.session.get(Topic, topic_id)
        assert topic is not None
        await w.topics.delete(topic)
        await w.commit()
    async with uow.read() as r:
        assert (await r.session.scalars(select(Test))).all() == []
        assert (await r.session.scalars(select(TestQuestion))).all() == []
        assert (await r.session.scalars(select(Job))).all() == []


async def test_prerequisite_view_derives_the_state(uow: UnitOfWorkFactory) -> None:
    user_id, topic_id = await _user_and_topic(uow)
    async with uow.write() as w:
        for position, known in enumerate([False, True]):
            w.topics.add_prerequisite(
                Prerequisite(
                    topic_id=topic_id,
                    position=position,
                    title=f"P{position}",
                    match_key=f"p{position}",
                    is_known=known,
                )
            )
        await w.commit()
    async with uow.read() as r:
        rows = await r.topics.prerequisites(user_id, topic_id)
    assert [(p.title, p.state) for p in rows] == [("P0", "open"), ("P1", "known")]
    assert all(isinstance(p, PrerequisiteView) for p in rows)


async def test_learner_reads_are_scoped(uow: UnitOfWorkFactory) -> None:
    _, topic_id = await _user_and_topic(uow, "a")
    other_id, _ = await _user_and_topic(uow, "b")
    async with uow.read() as r:
        assert await r.topics.get(other_id, topic_id) is None
        assert await r.topics.summary(other_id, topic_id) is None

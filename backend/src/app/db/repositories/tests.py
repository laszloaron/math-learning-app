"""Tests, questions and answers (docs/backend.md §3.4, §4).

The take-a-test reads use only `v_test_question_public` (answer secrecy). The key columns are
read through `questions_with_keys`, used by evaluation, the result page and *Explain*.
"""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Test, TestAnswer, TestQuestion, Topic
from app.db.views import TestQuestionPublic, TestSummary


class TestRepository:
    __test__ = False

    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def get(self, user_id: int, test_id: int) -> Test | None:
        return await self.s.scalar(
            select(Test)
            .join(Topic, Topic.id == Test.topic_id)
            .where(Test.id == test_id, Topic.user_id == user_id)
        )

    async def get_for_job(self, test_id: int) -> Test | None:
        return await self.s.get(Test, test_id)

    def add(self, test: Test) -> None:
        self.s.add(test)

    async def summaries(self, user_id: int, topic_id: int) -> Sequence[TestSummary]:
        stmt = (
            select(TestSummary)
            .join(Topic, Topic.id == TestSummary.topic_id)
            .where(Topic.user_id == user_id, TestSummary.topic_id == topic_id)
            .order_by(TestSummary.created_at.desc(), TestSummary.id.desc())
        )
        return (await self.s.scalars(stmt)).all()

    async def summary(self, test_id: int) -> TestSummary | None:
        return await self.s.get(TestSummary, test_id)

    async def count_for_topic(self, topic_id: int, exclude_id: int | None = None) -> int:
        stmt = select(func.count()).select_from(Test).where(Test.topic_id == topic_id)
        if exclude_id is not None:
            stmt = stmt.where(Test.id != exclude_id)
        return int(await self.s.scalar(stmt) or 0)

    async def earlier_stems(self, topic_id: int, exclude_test_id: int) -> list[str]:
        stmt = (
            select(TestQuestion.stem)
            .join(Test, Test.id == TestQuestion.test_id)
            .where(Test.topic_id == topic_id, Test.id != exclude_test_id)
            .order_by(Test.id, TestQuestion.position)
        )
        return list((await self.s.scalars(stmt)).all())

    async def public_questions(self, test_id: int) -> Sequence[TestQuestionPublic]:
        stmt = (
            select(TestQuestionPublic)
            .where(TestQuestionPublic.test_id == test_id)
            .order_by(TestQuestionPublic.position)
        )
        return (await self.s.scalars(stmt)).all()

    async def questions_with_keys(self, test_id: int) -> Sequence[TestQuestion]:
        stmt = (
            select(TestQuestion)
            .where(TestQuestion.test_id == test_id)
            .order_by(TestQuestion.position)
        )
        return (await self.s.scalars(stmt)).all()

    async def question_for_user(
        self, user_id: int, question_id: int
    ) -> tuple[TestQuestion, Test] | None:
        row = (
            await self.s.execute(
                select(TestQuestion, Test)
                .join(Test, Test.id == TestQuestion.test_id)
                .join(Topic, Topic.id == Test.topic_id)
                .where(TestQuestion.id == question_id, Topic.user_id == user_id)
            )
        ).first()
        return (row[0], row[1]) if row else None

    def add_question(self, question: TestQuestion) -> None:
        self.s.add(question)

    async def answers(self, test_id: int) -> dict[int, TestAnswer]:
        stmt = (
            select(TestAnswer)
            .join(TestQuestion, TestQuestion.id == TestAnswer.question_id)
            .where(TestQuestion.test_id == test_id)
        )
        return {a.question_id: a for a in (await self.s.scalars(stmt)).all()}

    async def answer(self, question_id: int) -> TestAnswer | None:
        return await self.s.get(TestAnswer, question_id)

    def add_answer(self, answer: TestAnswer) -> None:
        self.s.add(answer)

    async def delete_answer(self, question_id: int) -> None:
        await self.s.execute(delete(TestAnswer).where(TestAnswer.question_id == question_id))

    async def abandoned_exams(self, cutoff: datetime) -> Sequence[Test]:
        """Exams `in_progress` with no heartbeat since `cutoff` (backend.md §6.6)."""
        stmt = select(Test).where(
            Test.mode == "exam",
            Test.status == "in_progress",
            (Test.last_heartbeat_at.is_(None) & (Test.updated_at < cutoff))
            | (Test.last_heartbeat_at < cutoff),
        )
        return (await self.s.scalars(stmt)).all()

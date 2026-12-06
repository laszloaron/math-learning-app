"""Jobs (docs/backend.md §3.7). One row per resource and kind; *Retry* re-queues it."""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Job, Topic

ACTIVE = ("queued", "running")


class JobRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def get(self, job_id: int) -> Job | None:
        return await self.s.get(Job, job_id)

    def add(self, job: Job) -> None:
        self.s.add(job)

    async def for_explanation(self, topic_id: int) -> Job | None:
        return await self.s.scalar(
            select(Job).where(Job.topic_id == topic_id, Job.kind == "explanation")
        )

    async def for_video(self, video_id: int) -> Job | None:
        return await self.s.scalar(select(Job).where(Job.video_id == video_id))

    async def for_test(self, test_id: int, kind: str) -> Job | None:
        return await self.s.scalar(select(Job).where(Job.test_id == test_id, Job.kind == kind))

    async def for_chat_message(self, message_id: int) -> Job | None:
        return await self.s.scalar(select(Job).where(Job.chat_message_id == message_id))

    async def with_status(self, status: str) -> Sequence[Job]:
        return (await self.s.scalars(select(Job).where(Job.status == status))).all()

    async def active_ids_for_topic(self, topic_id: int) -> list[int]:
        stmt = select(Job.id).where(Job.topic_id == topic_id, Job.status.in_(ACTIVE))
        return list((await self.s.scalars(stmt)).all())

    async def active_ids_for_user(self, user_id: int) -> list[int]:
        stmt = (
            select(Job.id)
            .join(Topic, Topic.id == Job.topic_id)
            .where(Topic.user_id == user_id, Job.status.in_(ACTIVE))
        )
        return list((await self.s.scalars(stmt)).all())

    async def active_ids_for_video(self, video_id: int) -> list[int]:
        stmt = select(Job.id).where(Job.video_id == video_id, Job.status.in_(ACTIVE))
        return list((await self.s.scalars(stmt)).all())

    async def active_ids_for_chat(self, message_ids: list[int]) -> list[int]:
        if not message_ids:
            return []
        stmt = select(Job.id).where(Job.chat_message_id.in_(message_ids), Job.status.in_(ACTIVE))
        return list((await self.s.scalars(stmt)).all())

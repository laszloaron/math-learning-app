"""Videos and their scenes (docs/backend.md §3.3)."""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Topic, Video, VideoScene

ACTIVE = ("queued", "generating")


class VideoRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def get(self, user_id: int, video_id: int) -> Video | None:
        return await self.s.scalar(
            select(Video)
            .join(Topic, Topic.id == Video.topic_id)
            .where(Video.id == video_id, Topic.user_id == user_id)
        )

    async def get_for_job(self, video_id: int) -> Video | None:
        return await self.s.get(Video, video_id)

    def add(self, video: Video) -> None:
        self.s.add(video)

    async def delete(self, video: Video) -> None:
        await self.s.delete(video)

    async def list_for_topic(self, user_id: int, topic_id: int) -> Sequence[Video]:
        stmt = (
            select(Video)
            .join(Topic, Topic.id == Video.topic_id)
            .where(Topic.user_id == user_id, Video.topic_id == topic_id)
            .order_by(Video.created_at.desc(), Video.id.desc())
        )
        return (await self.s.scalars(stmt)).all()

    async def active_for_user(self, user_id: int) -> tuple[Video, str] | None:
        """The learner's active (queued or generating) video and its topic title (US-21)."""
        row = (
            await self.s.execute(
                select(Video, Topic.title)
                .join(Topic, Topic.id == Video.topic_id)
                .where(Topic.user_id == user_id, Video.status.in_(ACTIVE))
                .limit(1)
            )
        ).first()
        return (row[0], row[1]) if row else None

    async def queued_for_topic(self, topic_id: int) -> Video | None:
        return await self.s.scalar(
            select(Video).where(Video.topic_id == topic_id, Video.status == "queued")
        )

    async def ids_for_topic(self, topic_id: int) -> list[int]:
        return list(
            (await self.s.scalars(select(Video.id).where(Video.topic_id == topic_id))).all()
        )

    async def ids_for_user(self, user_id: int) -> list[int]:
        stmt = (
            select(Video.id).join(Topic, Topic.id == Video.topic_id).where(Topic.user_id == user_id)
        )
        return list((await self.s.scalars(stmt)).all())

    async def all_ids(self) -> set[int]:
        return set((await self.s.scalars(select(Video.id))).all())

    # --- scenes -------------------------------------------------------------------------------

    async def scenes(self, video_id: int) -> Sequence[VideoScene]:
        stmt = select(VideoScene).where(VideoScene.video_id == video_id).order_by(VideoScene.idx)
        return (await self.s.scalars(stmt)).all()

    async def scene(self, video_id: int, idx: int) -> VideoScene | None:
        return await self.s.scalar(
            select(VideoScene).where(VideoScene.video_id == video_id, VideoScene.idx == idx)
        )

    def add_scene(self, scene: VideoScene) -> None:
        self.s.add(scene)

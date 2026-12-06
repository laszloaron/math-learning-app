"""Topics and prerequisites (docs/backend.md §3.1, §3.2, §4).

Every read of learner data takes `user_id` first (B10). `get_for_job` is the one unscoped read,
for a job whose ownership was checked when it started.
"""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Prerequisite, Topic
from app.db.views import PrerequisiteView, TopicIncomingLink, TopicLineage, TopicSummary


def _like_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class TopicRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def get(self, user_id: int, topic_id: int) -> Topic | None:
        return await self.s.scalar(
            select(Topic).where(Topic.id == topic_id, Topic.user_id == user_id)
        )

    async def get_for_job(self, topic_id: int) -> Topic | None:
        return await self.s.get(Topic, topic_id)

    def add(self, topic: Topic) -> None:
        self.s.add(topic)

    async def delete(self, topic: Topic) -> None:
        await self.s.delete(topic)

    async def summary(self, user_id: int, topic_id: int) -> TopicSummary | None:
        return await self.s.scalar(
            select(TopicSummary).where(TopicSummary.id == topic_id, TopicSummary.user_id == user_id)
        )

    async def list_summaries(
        self, user_id: int, query: str | None = None
    ) -> Sequence[TopicSummary]:
        stmt = select(TopicSummary).where(TopicSummary.user_id == user_id)
        if query:
            stmt = stmt.where(TopicSummary.title.ilike(f"%{_like_escape(query)}%", escape="\\"))
        stmt = stmt.order_by(TopicSummary.created_at.desc(), TopicSummary.id.desc())
        return (await self.s.scalars(stmt)).all()

    async def newest_by_match_key(self, user_id: int, key: str) -> Topic | None:
        """The learner's newest topic with this key, whatever its status (§3.1)."""
        return await self.s.scalar(
            select(Topic)
            .where(Topic.user_id == user_id, Topic.match_key == key)
            .order_by(Topic.created_at.desc(), Topic.id.desc())
            .limit(1)
        )

    async def match_keys(self, user_id: int) -> set[str]:
        rows = await self.s.scalars(select(Topic.match_key).where(Topic.user_id == user_id))
        return set(rows.all())

    async def recent_titles(
        self, user_id: int, limit: int, exclude_id: int | None = None
    ) -> list[str]:
        stmt = select(Topic.title).where(Topic.user_id == user_id)
        if exclude_id is not None:
            stmt = stmt.where(Topic.id != exclude_id)
        stmt = stmt.order_by(Topic.created_at.desc(), Topic.id.desc()).limit(limit)
        return list((await self.s.scalars(stmt)).all())

    async def ids_for_user(self, user_id: int) -> list[int]:
        return list((await self.s.scalars(select(Topic.id).where(Topic.user_id == user_id))).all())

    # --- prerequisites ------------------------------------------------------------------------

    async def prerequisites(self, user_id: int, topic_id: int) -> Sequence[PrerequisiteView]:
        stmt = (
            select(PrerequisiteView)
            .join(Topic, Topic.id == PrerequisiteView.topic_id)
            .where(Topic.user_id == user_id, PrerequisiteView.topic_id == topic_id)
            .order_by(PrerequisiteView.position)
        )
        return (await self.s.scalars(stmt)).all()

    async def prerequisite(
        self, user_id: int, topic_id: int, prerequisite_id: int
    ) -> Prerequisite | None:
        return await self.s.scalar(
            select(Prerequisite)
            .join(Topic, Topic.id == Prerequisite.topic_id)
            .where(
                Topic.user_id == user_id,
                Prerequisite.topic_id == topic_id,
                Prerequisite.id == prerequisite_id,
            )
        )

    async def prerequisite_for_user(
        self, user_id: int, prerequisite_id: int
    ) -> Prerequisite | None:
        """A prerequisite of any of the learner's topics (topic create with a `from_prerequisite`
        id, US-14)."""
        return await self.s.scalar(
            select(Prerequisite)
            .join(Topic, Topic.id == Prerequisite.topic_id)
            .where(Topic.user_id == user_id, Prerequisite.id == prerequisite_id)
        )

    async def prerequisite_state(self, prerequisite_id: int) -> str | None:
        return await self.s.scalar(
            select(PrerequisiteView.state).where(PrerequisiteView.id == prerequisite_id)
        )

    async def prerequisite_rows(self, topic_id: int) -> Sequence[Prerequisite]:
        """For a topic already loaded with its owner check."""
        stmt = select(Prerequisite).where(Prerequisite.topic_id == topic_id)
        return (await self.s.scalars(stmt)).all()

    async def has_open_prerequisite(self, topic_id: int) -> bool:
        row = await self.s.scalar(
            select(PrerequisiteView.id)
            .where(PrerequisiteView.topic_id == topic_id, PrerequisiteView.state == "open")
            .limit(1)
        )
        return row is not None

    async def known_prerequisite_keys(self, topic_id: int) -> set[str]:
        rows = await self.s.scalars(
            select(PrerequisiteView.match_key).where(
                PrerequisiteView.topic_id == topic_id, PrerequisiteView.state == "known"
            )
        )
        return set(rows.all())

    def add_prerequisite(self, row: Prerequisite) -> None:
        self.s.add(row)

    async def links_to(self, topic_id: int) -> Sequence[Prerequisite]:
        """Prerequisite rows whose link points at this topic (to set `link_deleted_at`)."""
        return (
            await self.s.scalars(
                select(Prerequisite).where(Prerequisite.linked_topic_id == topic_id)
            )
        ).all()

    async def incoming_links(self, user_id: int, topic_id: int) -> Sequence[TopicIncomingLink]:
        stmt = (
            select(TopicIncomingLink)
            .join(Topic, Topic.id == TopicIncomingLink.from_topic_id)
            .where(Topic.user_id == user_id, TopicIncomingLink.topic_id == topic_id)
            .order_by(TopicIncomingLink.from_topic_title)
        )
        return (await self.s.scalars(stmt)).all()

    async def lineage(self, user_id: int, topic_id: int) -> list[tuple[int, str]]:
        """Ancestors, the root first (the breadcrumb fallback, US-17)."""
        stmt = (
            select(Topic.id, Topic.title)
            .join(TopicLineage, TopicLineage.ancestor_id == Topic.id)
            .where(TopicLineage.topic_id == topic_id, Topic.user_id == user_id)
            .order_by(TopicLineage.depth.desc())
        )
        return [(row[0], row[1]) for row in (await self.s.execute(stmt)).all()]

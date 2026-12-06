"""Q&A sessions, messages and concepts (docs/backend.md §3.5, §4)."""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ChatConcept, ChatMessage, ChatSession, Topic
from app.db.views import ChatSkippedConcept

LEARNER_KINDS = ("question", "explain_request")


class ChatRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def session_for_topic(self, topic_id: int) -> ChatSession | None:
        """For a topic already loaded with its owner check."""
        return await self.s.scalar(select(ChatSession).where(ChatSession.topic_id == topic_id))

    def add(self, row: ChatSession | ChatMessage | ChatConcept) -> None:
        self.s.add(row)

    async def delete_session(self, row: ChatSession) -> None:
        await self.s.delete(row)

    async def messages(self, session_id: int) -> Sequence[ChatMessage]:
        stmt = (
            select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.id)
        )
        return (await self.s.scalars(stmt)).all()

    async def message(self, user_id: int, topic_id: int, message_id: int) -> ChatMessage | None:
        return await self.s.scalar(
            select(ChatMessage)
            .join(ChatSession, ChatSession.id == ChatMessage.session_id)
            .join(Topic, Topic.id == ChatSession.topic_id)
            .where(
                ChatMessage.id == message_id,
                Topic.user_id == user_id,
                Topic.id == topic_id,
            )
        )

    async def get_for_job(self, message_id: int) -> ChatMessage | None:
        return await self.s.get(ChatMessage, message_id)

    async def last_learner_message(self, session_id: int) -> ChatMessage | None:
        return await self.s.scalar(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id, ChatMessage.kind.in_(LEARNER_KINDS))
            .order_by(ChatMessage.id.desc())
            .limit(1)
        )

    async def replies(self, message_id: int) -> Sequence[ChatMessage]:
        stmt = select(ChatMessage).where(ChatMessage.reply_to_id == message_id)
        return (await self.s.scalars(stmt)).all()

    async def skipped_keys(self, session_id: int) -> set[str]:
        rows = await self.s.scalars(
            select(ChatSkippedConcept.match_key).where(ChatSkippedConcept.session_id == session_id)
        )
        return set(rows.all())

    async def concepts(self, message_ids: list[int]) -> Sequence[ChatConcept]:
        if not message_ids:
            return []
        stmt = (
            select(ChatConcept)
            .where(ChatConcept.message_id.in_(message_ids))
            .order_by(ChatConcept.message_id, ChatConcept.position)
        )
        return (await self.s.scalars(stmt)).all()

    async def concept_for_user(self, user_id: int, concept_id: int) -> ChatConcept | None:
        return await self.s.scalar(
            select(ChatConcept)
            .join(ChatMessage, ChatMessage.id == ChatConcept.message_id)
            .join(ChatSession, ChatSession.id == ChatMessage.session_id)
            .join(Topic, Topic.id == ChatSession.topic_id)
            .where(ChatConcept.id == concept_id, Topic.user_id == user_id)
        )

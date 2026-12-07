"""Q&A schemas (architecture.md §6; backend.md §3.5). Held answers never appear here: the
service drops them before the view is built."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field

from app.api.schemas.common import MAX_PROMPT, ModelId, Request
from app.domain.enums import ChatKind, ChatRole, ChatStatus
from app.services.chat import ChatMessageView, ChatView


class AskIn(Request):
    text: Annotated[str, Field(min_length=1, max_length=MAX_PROMPT)]
    model: ModelId


class ChatConceptOut(BaseModel):
    id: int
    title: str
    started_topic_id: int | None  # set: the button is no longer clickable


class ChatMessageOut(BaseModel):
    id: int
    role: ChatRole
    kind: ChatKind
    status: ChatStatus
    text: str
    created_at: datetime
    reply_to_id: int | None
    error: str | None
    concepts: list[ChatConceptOut]

    @classmethod
    def of(cls, m: ChatMessageView) -> "ChatMessageOut":
        return cls(
            id=m.id,
            role=ChatRole(m.role),
            kind=ChatKind(m.kind),
            status=ChatStatus(m.status),
            text=m.text,
            created_at=m.created_at,
            reply_to_id=m.reply_to_id,
            error=m.error,
            concepts=[
                ChatConceptOut(id=c.id, title=c.title, started_topic_id=c.started_topic_id)
                for c in m.concepts
            ],
        )


class ChatOut(BaseModel):
    topic_id: int
    messages: list[ChatMessageOut]

    @classmethod
    def of(cls, view: ChatView) -> "ChatOut":
        return cls(topic_id=view.topic_id, messages=[ChatMessageOut.of(m) for m in view.messages])

"""Topic, prerequisite and video schemas (architecture.md §6; backend.md §6.7)."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field

from app.api.schemas.common import MAX_TOPIC, IdTitle, ModelId, Prompt, Request
from app.db.views import PrerequisiteView, TopicSummary
from app.domain.enums import DetailLevel, PrerequisiteState, TopicStatus, VideoStatus
from app.services.topics import OpenResult, TopicDetail
from app.services.videos import VideoView


class VideoConfigIn(Request):
    prompt: Prompt | None = None
    model: ModelId


class TopicCreateIn(Request):
    topic: Annotated[str, Field(min_length=1, max_length=MAX_TOPIC)]
    detail_level: DetailLevel
    user_prompt: Prompt | None = None
    model: ModelId
    from_prerequisite_id: int | None = None
    from_chat_concept_id: int | None = None
    video: VideoConfigIn | None = None  # US-11: a video queued at setup


class TopicRenameIn(Request):
    title: Annotated[str, Field(min_length=1, max_length=MAX_TOPIC)]


class PrerequisiteKnownIn(Request):
    known: bool = True


class TopicSummaryOut(BaseModel):
    id: int
    title: str
    status: TopicStatus
    explanation_unlocked: bool
    created_at: datetime
    explanation_busy: bool
    video_active: bool
    video_busy: bool
    test_busy: bool

    @classmethod
    def of(cls, s: TopicSummary) -> "TopicSummaryOut":
        return cls(
            id=s.id,
            title=s.title,
            status=TopicStatus(s.status),
            explanation_unlocked=bool(s.explanation_unlocked),
            created_at=s.created_at,
            explanation_busy=bool(s.explanation_busy),
            video_active=bool(s.video_active),
            video_busy=bool(s.video_busy),
            test_busy=bool(s.test_busy),
        )


class PrerequisiteOut(BaseModel):
    id: int
    position: int
    title: str
    reason: str
    state: PrerequisiteState  # derived in v_prerequisite (backend.md §4)
    linked_topic_id: int | None
    linked_topic_title: str | None

    @classmethod
    def of(cls, p: PrerequisiteView) -> "PrerequisiteOut":
        return cls(
            id=p.id,
            position=p.position,
            title=p.title,
            reason=p.reason,
            state=PrerequisiteState(p.state),
            linked_topic_id=p.linked_topic_id,
            linked_topic_title=p.linked_topic_title,
        )


class TopicDetailOut(TopicSummaryOut):
    detail_level: DetailLevel
    user_prompt: str | None
    model: str
    created_from_topic_id: int | None
    explanation_md: str | None  # only when unlocked
    prerequisites: list[PrerequisiteOut]
    lineage: list[IdTitle]
    error: str | None

    @classmethod
    def from_detail(cls, d: TopicDetail) -> "TopicDetailOut":
        return cls(
            **TopicSummaryOut.of(d.summary).model_dump(),
            detail_level=DetailLevel(d.detail_level),
            user_prompt=d.user_prompt,
            model=d.model,
            created_from_topic_id=d.created_from_topic_id,
            explanation_md=d.explanation_md,
            prerequisites=[PrerequisiteOut.of(p) for p in d.prerequisites],
            lineage=[IdTitle(id=i, title=t) for i, t in d.lineage],
            error=d.error,
        )


class DeleteImpactOut(BaseModel):
    """US-06: the topics whose prerequisite links point to this one."""

    linked_from: list[IdTitle]


class SuggestionsOut(BaseModel):
    topics: list[str]


class OpenPrerequisiteOut(BaseModel):
    """Either an existing topic to open (`topic_id`), or the prefill for a new one."""

    topic_id: int | None
    title: str | None
    from_prerequisite_id: int | None

    @classmethod
    def of(cls, r: OpenResult) -> "OpenPrerequisiteOut":
        return cls(topic_id=r.topic_id, title=r.title, from_prerequisite_id=r.from_prerequisite_id)


class VideoOut(BaseModel):
    id: int
    topic_id: int
    status: VideoStatus
    user_prompt: str | None
    model: str
    duration_s: float | None
    created_at: datetime
    error: str | None
    url: str | None
    subtitles_url: str | None

    @classmethod
    def of(cls, v: VideoView) -> "VideoOut":
        return cls(
            id=v.id,
            topic_id=v.topic_id,
            status=VideoStatus(v.status),
            user_prompt=v.user_prompt,
            model=v.model,
            duration_s=v.duration_s,
            created_at=v.created_at,
            error=v.error,
            url=v.url,
            subtitles_url=v.subtitles_url,
        )


class VideoCreateIn(VideoConfigIn):
    pass

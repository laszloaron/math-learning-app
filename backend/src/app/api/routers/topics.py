"""`/api/topics` with prerequisites and videos (architecture.md §6; US-02 - US-24, US-38, US-42).
Long operations answer 202 with the resource in its `generating` state."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import Container, CurrentUser, current_user
from app.api.schemas.common import IdTitle
from app.api.schemas.topics import (
    DeleteImpactOut,
    OpenPrerequisiteOut,
    PrerequisiteKnownIn,
    SuggestionsOut,
    TopicCreateIn,
    TopicDetailOut,
    TopicRenameIn,
    TopicSummaryOut,
    VideoCreateIn,
    VideoOut,
)
from app.domain.errors import Invalid
from app.services.topics import VideoRequest

router = APIRouter(tags=["topics"], dependencies=[Depends(current_user)])


async def _detail(container: Container, user_id: int, topic_id: int) -> TopicDetailOut:
    return TopicDetailOut.from_detail(await container.topics.detail(user_id, topic_id))


@router.get("/topics")
async def list_topics(
    user: CurrentUser,
    container: Container,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> list[TopicSummaryOut]:
    """US-02 list, US-04 search (`q`)."""
    return [TopicSummaryOut.of(s) for s in await container.topics.list_topics(user.id, q)]


@router.get("/topics/suggestions")
async def suggestions(user: CurrentUser, container: Container) -> SuggestionsOut:
    return SuggestionsOut(topics=await container.suggestions.suggest(user.id))


@router.post("/topics", status_code=status.HTTP_202_ACCEPTED)
async def create_topic(
    body: TopicCreateIn, user: CurrentUser, container: Container
) -> TopicDetailOut:
    """Stage 0 runs first: a vague or non-math topic is a 422 `needs_clarification`."""
    topic = await container.topics.create(
        user.id,
        topic_text=body.topic,
        detail_level=body.detail_level,
        user_prompt=body.user_prompt,
        model=body.model,
        from_prerequisite_id=body.from_prerequisite_id,
        from_chat_concept_id=body.from_chat_concept_id,
        video=VideoRequest(prompt=body.video.prompt, model=body.video.model)
        if body.video
        else None,
    )
    return await _detail(container, user.id, topic.id)


@router.get("/topics/{topic_id}")
async def get_topic(topic_id: int, user: CurrentUser, container: Container) -> TopicDetailOut:
    return await _detail(container, user.id, topic_id)


@router.patch("/topics/{topic_id}")
async def rename_topic(
    topic_id: int, body: TopicRenameIn, user: CurrentUser, container: Container
) -> TopicDetailOut:
    await container.topics.rename(user.id, topic_id, body.title)
    return await _detail(container, user.id, topic_id)


@router.delete("/topics/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_topic(topic_id: int, user: CurrentUser, container: Container) -> None:
    await container.topics.delete(user.id, topic_id)


@router.get("/topics/{topic_id}/delete-impact")
async def delete_impact(topic_id: int, user: CurrentUser, container: Container) -> DeleteImpactOut:
    links = await container.topics.delete_impact(user.id, topic_id)
    return DeleteImpactOut(linked_from=[IdTitle(id=i, title=t) for i, t in links])


@router.post("/topics/{topic_id}/retry", status_code=status.HTTP_202_ACCEPTED)
async def retry_topic(topic_id: int, user: CurrentUser, container: Container) -> TopicDetailOut:
    await container.topics.retry(user.id, topic_id)
    return await _detail(container, user.id, topic_id)


@router.post("/topics/{topic_id}/unlock")
async def unlock_topic(topic_id: int, user: CurrentUser, container: Container) -> TopicDetailOut:
    """US-16: show the explanation without opening the prerequisites."""
    await container.topics.unlock(user.id, topic_id)
    return await _detail(container, user.id, topic_id)


# --- prerequisites (US-13 - US-17, US-42) -----------------------------------------------------


@router.post("/topics/{topic_id}/prerequisites/{pid}/open")
async def open_prerequisite(
    topic_id: int, pid: int, user: CurrentUser, container: Container
) -> OpenPrerequisiteOut:
    return OpenPrerequisiteOut.of(await container.topics.open_prerequisite(user.id, topic_id, pid))


@router.patch("/topics/{topic_id}/prerequisites/{pid}")
async def mark_prerequisite(
    topic_id: int,
    pid: int,
    body: PrerequisiteKnownIn,
    user: CurrentUser,
    container: Container,
) -> TopicDetailOut:
    """US-15: mark as known (the only change a learner can make; it can't be undone)."""
    if not body.known:
        raise Invalid("A prerequisite can only be marked as known.")
    await container.topics.mark_prerequisite_known(user.id, topic_id, pid)
    return await _detail(container, user.id, topic_id)


# --- videos of a topic (US-19 - US-24) ----------------------------------------------------------


@router.get("/topics/{topic_id}/videos")
async def list_videos(topic_id: int, user: CurrentUser, container: Container) -> list[VideoOut]:
    return [VideoOut.of(v) for v in await container.videos.list_videos(user.id, topic_id)]


@router.post("/topics/{topic_id}/videos", status_code=status.HTTP_202_ACCEPTED)
async def request_video(
    topic_id: int, body: VideoCreateIn, user: CurrentUser, container: Container
) -> VideoOut:
    """409 while another video of the learner is active (one at a time)."""
    return VideoOut.of(await container.videos.request(user.id, topic_id, body.prompt, body.model))


@router.post("/videos/{video_id}/cancel", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_video(video_id: int, user: CurrentUser, container: Container) -> None:
    await container.videos.cancel(user.id, video_id)


@router.post("/videos/{video_id}/retry", status_code=status.HTTP_202_ACCEPTED)
async def retry_video(video_id: int, user: CurrentUser, container: Container) -> VideoOut:
    """Redoes only the failed scenes (video-pipeline.md, resume)."""
    return VideoOut.of(await container.videos.retry(user.id, video_id))

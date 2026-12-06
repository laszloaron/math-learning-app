"""`/api/topics/{id}/chat` (architecture.md §6; US-32 - US-37)."""

from fastapi import APIRouter, Depends, status

from app.api.deps import Container, CurrentUser, current_user
from app.api.schemas.chat import AskIn, ChatOut

router = APIRouter(
    prefix="/topics/{topic_id}/chat", tags=["chat"], dependencies=[Depends(current_user)]
)


@router.get("")
async def get_chat(topic_id: int, user: CurrentUser, container: Container) -> ChatOut:
    return ChatOut.of(await container.chat.get(user.id, topic_id))


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def close_chat(topic_id: int, user: CurrentUser, container: Container) -> None:
    """US-34: closing deletes the session."""
    await container.chat.close(user.id, topic_id)


@router.post("/messages", status_code=status.HTTP_202_ACCEPTED)
async def ask(topic_id: int, body: AskIn, user: CurrentUser, container: Container) -> ChatOut:
    return ChatOut.of(await container.chat.ask(user.id, topic_id, body.text, body.model))


@router.post("/messages/{message_id}/continue")
async def continue_(
    topic_id: int, message_id: int, user: CurrentUser, container: Container
) -> ChatOut:
    """US-35/36: show the held answer, skipping the listed concepts."""
    return ChatOut.of(await container.chat.continue_(user.id, topic_id, message_id))


@router.post("/messages/{message_id}/retry", status_code=status.HTTP_202_ACCEPTED)
async def retry(topic_id: int, message_id: int, user: CurrentUser, container: Container) -> ChatOut:
    return ChatOut.of(await container.chat.retry(user.id, topic_id, message_id))

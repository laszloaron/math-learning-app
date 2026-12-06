"""Tests (architecture.md §6; backend.md §6.6 "Opening a test", "Closing the page"; US-25 - 31)."""

from fastapi import APIRouter, Depends, Request, status
from pydantic import ValidationError

from app.api.deps import Container, CurrentUser, current_user
from app.api.schemas.chat import ChatOut
from app.api.schemas.tests import (
    AnswersIn,
    ExplainIn,
    TestCreateIn,
    TestForTakingOut,
    TestItemOut,
    TestResultOut,
)
from app.domain.errors import Invalid

router = APIRouter(tags=["tests"], dependencies=[Depends(current_user)])

MAX_BEACON_BYTES = 64 * 1024


@router.get("/topics/{topic_id}/tests")
async def list_tests(topic_id: int, user: CurrentUser, container: Container) -> list[TestItemOut]:
    return [TestItemOut.of(t) for t in await container.tests.list_tests(user.id, topic_id)]


@router.post("/topics/{topic_id}/tests", status_code=status.HTTP_202_ACCEPTED)
async def create_test(
    topic_id: int, body: TestCreateIn, user: CurrentUser, container: Container
) -> TestItemOut:
    item = await container.tests.create(
        user.id,
        topic_id,
        question_types=body.question_types,
        mode=body.mode,
        difficulty=body.difficulty,
        user_prompt=body.user_prompt,
        model=body.model,
    )
    return TestItemOut.of(item)


@router.post("/tests/{test_id}/open")
async def open_test(test_id: int, user: CurrentUser, container: Container) -> TestForTakingOut:
    """Starts or continues the test; the questions come without keys. A reopened exam: 409."""
    return TestForTakingOut.of(await container.tests.open(user.id, test_id))


@router.put("/tests/{test_id}/answers", status_code=status.HTTP_204_NO_CONTENT)
async def save_answers(
    test_id: int, body: AnswersIn, user: CurrentUser, container: Container
) -> None:
    await container.tests.save_answers(user.id, test_id, body.updates())


@router.post("/tests/{test_id}/evaluate", status_code=status.HTTP_202_ACCEPTED)
async def evaluate_test(
    test_id: int, user: CurrentUser, container: Container, body: AnswersIn | None = None
) -> TestItemOut:
    updates = body.updates() if body else None
    return TestItemOut.of(await container.tests.evaluate(user.id, test_id, updates))


@router.get("/tests/{test_id}/result")
async def test_result(test_id: int, user: CurrentUser, container: Container) -> TestResultOut:
    return TestResultOut.of(await container.tests.result(user.id, test_id))


@router.post("/tests/{test_id}/retry", status_code=status.HTTP_202_ACCEPTED)
async def retry_test(test_id: int, user: CurrentUser, container: Container) -> TestItemOut:
    return TestItemOut.of(await container.tests.retry(user.id, test_id))


@router.post("/tests/{test_id}/heartbeat", status_code=status.HTTP_204_NO_CONTENT)
async def heartbeat(test_id: int, user: CurrentUser, container: Container) -> None:
    await container.tests.heartbeat(user.id, test_id)


@router.post(
    "/tests/{test_id}/leave",
    status_code=status.HTTP_204_NO_CONTENT,
    openapi_extra={
        "requestBody": {
            "required": False,
            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/AnswersIn"}}},
        }
    },
)
async def leave(test_id: int, request: Request, user: CurrentUser, container: Container) -> None:
    """The `sendBeacon` on `pagehide`. A beacon may arrive as `text/plain`, so the body is parsed
    here, whatever its content type; an empty body means no answers to save."""
    raw = await request.body()
    if len(raw) > MAX_BEACON_BYTES:
        raise Invalid("The request is too large.")
    updates = []
    if raw.strip():
        try:
            updates = AnswersIn.model_validate_json(raw).updates()
        except ValidationError as exc:
            raise Invalid("The answers are not valid.") from exc
    await container.tests.leave(user.id, test_id, updates)


@router.post("/tests/questions/{question_id}/explain", status_code=status.HTTP_202_ACCEPTED)
async def explain_question(
    question_id: int, body: ExplainIn, user: CurrentUser, container: Container
) -> ChatOut:
    """US-31: sends the T1 message to the topic's Q&A (started if there is none)."""
    return ChatOut.of(await container.chat.explain_question(user.id, question_id, body.model))

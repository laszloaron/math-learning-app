"""Test schemas (backend.md §6.7): two families.

- `TestForTakingOut` comes from `v_test_question_public`: it has **no key field** (no
  `correct_index`, `answer_value`, `rubric`, `reference_answer`, `distractor_notes`,
  `solution_code`, `objective`, `is_correct`). The API test asserts that none of these names
  appears in any response of a non-evaluated test (answer secrecy).
- `TestResultOut` exists only for `evaluated` tests.
"""

import json
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, Field

from app.api.schemas.common import MAX_PROMPT, ModelId, Prompt, Request
from app.db.models import TestAnswer
from app.db.views import TestQuestionPublic
from app.domain.enums import Difficulty, QuestionType, TestMode, TestStatus
from app.services.tests import (
    AnswerUpdate,
    ResultItem,
    TestForTaking,
    TestListItem,
    TestResult,
)

MAX_ANSWERS = 10


class TestCreateIn(Request):
    __test__ = False

    question_types: Annotated[list[QuestionType], Field(min_length=1, max_length=3)]
    mode: TestMode
    difficulty: Difficulty
    user_prompt: Prompt | None = None
    model: ModelId


class AnswerIn(Request):
    question_id: int
    choice_index: Annotated[int, Field(ge=0, le=3)] | None = None
    text: Annotated[str, Field(max_length=MAX_PROMPT)] | None = None

    def update(self) -> AnswerUpdate:
        return AnswerUpdate(
            question_id=self.question_id, choice_index=self.choice_index, text=self.text
        )


class AnswersIn(Request):
    answers: Annotated[list[AnswerIn], Field(default_factory=list, max_length=MAX_ANSWERS)]

    def updates(self) -> list[AnswerUpdate]:
        return [a.update() for a in self.answers]


class TestItemOut(BaseModel):
    __test__ = False

    id: int
    topic_id: int
    mode: TestMode
    difficulty: Difficulty
    status: TestStatus
    score: int | None
    created_at: datetime
    answered_count: int
    error: str | None

    @classmethod
    def of(cls, item: TestListItem) -> "TestItemOut":
        s = item.summary
        return cls(
            id=s.id,
            topic_id=s.topic_id,
            mode=TestMode(s.mode),
            difficulty=Difficulty(s.difficulty),
            status=TestStatus(s.status),
            score=s.score,
            created_at=s.created_at,
            answered_count=s.answered_count,
            error=item.error,
        )


class PublicQuestionOut(BaseModel):
    id: int
    position: int
    type: QuestionType
    stem: str
    options: list[str] | None

    @classmethod
    def of(cls, q: TestQuestionPublic) -> "PublicQuestionOut":
        options: Any = json.loads(q.options) if q.options else None
        return cls(
            id=q.id, position=q.position, type=QuestionType(q.type), stem=q.stem, options=options
        )


class SavedAnswerOut(BaseModel):
    """The learner's own saved input; no grading fields."""

    question_id: int
    choice_index: int | None
    text: str | None

    @classmethod
    def of(cls, a: TestAnswer) -> "SavedAnswerOut":
        return cls(question_id=a.question_id, choice_index=a.choice_index, text=a.text)


class TestForTakingOut(BaseModel):
    __test__ = False

    id: int
    topic_id: int
    mode: TestMode
    status: TestStatus
    questions: list[PublicQuestionOut]
    answers: list[SavedAnswerOut]

    @classmethod
    def of(cls, t: TestForTaking) -> "TestForTakingOut":
        return cls(
            id=t.id,
            topic_id=t.topic_id,
            mode=TestMode(t.mode),
            status=TestStatus(t.status),
            questions=[PublicQuestionOut.of(q) for q in t.questions],
            answers=[SavedAnswerOut.of(a) for a in t.answers.values()],
        )


class ResultItemOut(BaseModel):
    question_id: int
    position: int
    type: QuestionType
    stem: str
    options: list[str] | None
    answer: str
    correct_answer: str
    is_correct: bool
    correct_index: int | None
    distractor_notes: list[str] | None
    judge_justification: str | None

    @classmethod
    def of(cls, item: ResultItem) -> "ResultItemOut":
        q = item.question
        return cls(
            question_id=q.id,
            position=q.position,
            type=q.type,
            stem=q.stem,
            options=q.options,
            answer=item.answer_text,
            correct_answer=item.correct_answer,
            is_correct=item.is_correct,
            correct_index=q.correct_index,
            distractor_notes=q.distractor_notes,
            judge_justification=item.answer.judge_justification if item.answer else None,
        )


class TestResultOut(BaseModel):
    __test__ = False

    id: int
    topic_id: int
    mode: TestMode
    difficulty: Difficulty
    score: int
    evaluated_at: datetime | None
    items: list[ResultItemOut]

    @classmethod
    def of(cls, r: TestResult) -> "TestResultOut":
        return cls(
            id=r.id,
            topic_id=r.topic_id,
            mode=TestMode(r.mode),
            difficulty=Difficulty(r.difficulty),
            score=r.score,
            evaluated_at=r.evaluated_at,
            items=[ResultItemOut.of(i) for i in r.items],
        )


class ExplainIn(Request):
    model: ModelId

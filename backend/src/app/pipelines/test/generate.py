"""Steps 2 and 4 of test generation: P1 (generate) and P2 (repair), docs/test-pipeline.md §4,
§8.2, §8.3.

`GeneratedTest` has one schema variant per question type (§8.2), so a type's fields are required
for it and absent for the others. Range rules (4 options, a key in 0-3, 0-10 decimals, 2-4 rubric
points) are validators, not schema keywords: OpenAI's strict mode doesn't accept `minimum`, and
a violation counts as a schema error (retried once by `StepLLM`). The counts per type are
checked in code against `question_counts`, also as a schema error (§8.2).
"""

import json
from collections import Counter
from collections.abc import Callable
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

from app.domain.enums import DetailLevel, Difficulty, QuestionType
from app.llm.schema import register
from app.llm.types import LLM
from app.prompts.library import PromptLibrary

QUESTIONS_PER_TEST = 5
MAX_DECIMALS = 10


class _Question(BaseModel):
    objective: str
    stem: str


class McDraft(_Question):
    type: Literal["multiple_choice"]
    options: list[str] = Field(json_schema_extra={"minItems": 4, "maxItems": 4})
    correct_index: int
    distractor_notes: list[str]

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if len(self.options) != 4:
            raise ValueError("a multiple-choice question needs exactly 4 options")
        if not 0 <= self.correct_index <= 3:
            raise ValueError("correct_index must be 0-3")
        if len({" ".join(o.split()).casefold() for o in self.options}) != 4:
            raise ValueError("the 4 options must differ")
        return self


class NumericalDraft(_Question):
    type: Literal["numerical"]
    solution_code: str
    stated_answer: float
    decimals: int

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if not 0 <= self.decimals <= MAX_DECIMALS:
            raise ValueError(f"decimals must be 0-{MAX_DECIMALS}")
        return self


class TheoreticalDraft(_Question):
    type: Literal["theoretical"]
    reference_answer: str
    rubric: list[str] = Field(json_schema_extra={"minItems": 2, "maxItems": 4})

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if not 2 <= len([r for r in self.rubric if r.strip()]) <= 4:
            raise ValueError("a theoretical question needs 2-4 rubric points")
        return self


QuestionDraft = McDraft | NumericalDraft | TheoreticalDraft


@register
class GeneratedTest(BaseModel):
    objectives: list[str]
    questions: list[QuestionDraft]


class TestConfig(BaseModel):
    __test__ = False

    title: str
    detail_level: DetailLevel
    explanation_md: str
    difficulty: Difficulty
    user_prompt: str | None
    earlier_stems: list[str]


def count_check(counts: dict[QuestionType, int]) -> Callable[["GeneratedTest"], None]:
    expected = {str(t): n for t, n in counts.items() if n > 0}

    def check(result: GeneratedTest) -> None:
        got = dict(Counter(q.type for q in result.questions))
        if got != expected:
            raise ValueError(f"question counts {got} differ from {expected}")

    return check


def counts_json(counts: dict[QuestionType, int]) -> str:
    return json.dumps({str(t): counts.get(t, 0) for t in QuestionType})


class TestGenerator:
    __test__ = False

    def __init__(self, prompts: PromptLibrary) -> None:
        self.prompts = prompts

    def _data(self, config: TestConfig, counts: dict[QuestionType, int]) -> dict[str, object]:
        return {
            "difficulty": str(config.difficulty),
            "topic_title": config.title,
            "detail_level": str(config.detail_level),
            "explanation_markdown": config.explanation_md,
            "question_counts": counts_json(counts),
            "earlier_questions": "\n".join(config.earlier_stems) or "none",
            "learner_prompt": config.user_prompt or "none",
        }

    async def generate(
        self, llm: LLM, config: TestConfig, counts: dict[QuestionType, int]
    ) -> GeneratedTest:
        prompt = self.prompts.render("test", "generate", **self._data(config, counts))
        return await llm.generate_structured(prompt, GeneratedTest, count_check(counts))

    async def repair(
        self,
        llm: LLM,
        config: TestConfig,
        counts: dict[QuestionType, int],
        kept_stems: list[str],
        failed: list[tuple[str, str]],
    ) -> GeneratedTest:
        """P2: replacements for the failed questions only (`counts` covers only them)."""
        prompt = self.prompts.render(
            "test",
            "repair",
            **self._data(config, counts),
            kept_questions="\n".join(kept_stems) or "none",
            failed_questions="\n\n".join(f"{stem}\nReason: {reason}" for stem, reason in failed),
        )
        return await llm.generate_structured(prompt, GeneratedTest, count_check(counts))

"""`TestGenerationPipeline` (test-pipeline.md §4): verification by the MC solver, a repair
round for the failed slots, duplicates, the option shuffle keeping the key right."""

import random
import re
from collections.abc import Callable
from typing import Any, TypeVar

import pytest
from pydantic import BaseModel

from app.domain.enums import DetailLevel, Difficulty, QuestionType
from app.domain.errors import JobFailed
from app.jobs.context import JobContext, MemoryStageStore
from app.llm.errors import LLMBadOutput
from app.llm.types import Prompt
from app.pipelines.test.generate import TestConfig, TestGenerator
from app.pipelines.test.pipeline import TestGenerationPipeline
from app.pipelines.test.question_types import (
    AnswerIn,
    FinalQuestion,
    HandlerSet,
    McCheck,
    TheoreticalHandler,
)
from app.prompts.library import PromptLibrary
from tests.fakes import FakeLLM, FakeSandbox, Script

T = TypeVar("T", bound=BaseModel)
MC = QuestionType.MULTIPLE_CHOICE
CONFIG = TestConfig(
    title="Dot Product",
    detail_level=DetailLevel.REFRESH,
    explanation_md="## Key Idea\n\nThe dot product...",
    difficulty=Difficulty.EASY,
    user_prompt=None,
    earlier_stems=[],
)


class Solver:
    """The P3 solver: marks the option whose text starts with "right" (it can't see the key,
    and the options come shuffled). `wrong_stems` makes it disagree with the key."""

    step = "test.mc_solver"

    def __init__(self, wrong_stems: set[str] | None = None) -> None:
        self.wrong_stems = wrong_stems or set()

    async def generate(self, prompt: Prompt) -> str:
        raise AssertionError("not used")

    async def generate_structured(
        self, prompt: Prompt, schema: type[T], check: Callable[[T], None] | None = None
    ) -> T:
        text = prompt.messages[-1].content
        options = re.findall(r"^(\d): (.*)$", text, re.M)
        wrong = any(stem in text for stem in self.wrong_stems)
        flags = [o.startswith("wrong one") if wrong else o.startswith("right") for _, o in options]
        result = McCheck(work="...", option_is_correct=flags, issues=None)
        return schema.model_validate(result.model_dump())


def mc(stem: str) -> dict[str, Any]:
    return {
        "type": "multiple_choice",
        "objective": "Compute a dot product",
        "stem": stem,
        "options": ["right answer", "wrong one", "wrong two", "wrong three"],
        "correct_index": 0,
        "distractor_notes": ["n1", "n2", "n3"],
    }


def _pipeline(script: Script, solver: Solver, seed: int = 1) -> TestGenerationPipeline:
    prompts = PromptLibrary()
    rng = random.Random(seed)
    handlers = HandlerSet(
        prompts,
        sandbox=FakeSandbox(),
        solver=solver,
        checker=FakeLLM("test.theory_check", script),
        rng=rng,
    )
    return TestGenerationPipeline(
        generator=TestGenerator(prompts),
        handlers=handlers,
        generator_llm=FakeLLM("test.generate", script),
        repair_llm=FakeLLM("test.repair", script),
        rng=rng,
    )


def _ctx() -> JobContext:
    return JobContext(1, MemoryStageStore(), {})


async def test_verified_questions_keep_their_key_after_the_shuffle() -> None:
    stems = [f"Question {i}?" for i in range(5)]
    script = Script().add(
        "test.generate", {"objectives": ["o"], "questions": [mc(s) for s in stems]}
    )
    questions = await _pipeline(script, Solver()).run(CONFIG, {MC: 5}, _ctx())
    assert [q.stem for q in questions] == stems
    for q in questions:
        assert q.options is not None and q.correct_index is not None
        assert q.options[q.correct_index] == "right answer"
        assert q.distractor_notes is not None and q.distractor_notes[q.correct_index] == ""


async def test_a_failed_question_is_repaired() -> None:
    stems = [f"Question {i}?" for i in range(5)]
    script = (
        Script()
        .add("test.generate", {"objectives": ["o"], "questions": [mc(s) for s in stems]})
        .add("test.repair", {"objectives": ["o"], "questions": [mc("Replacement?")]})
    )
    questions = await _pipeline(script, Solver(wrong_stems={"Question 3?"})).run(
        CONFIG, {MC: 5}, _ctx()
    )
    assert "Question 3?" not in [q.stem for q in questions]
    assert "Replacement?" in [q.stem for q in questions]
    repair_prompt = script.prompts["test.repair"][0].messages[-1].content
    assert "Question 3?" in repair_prompt


async def test_duplicates_fail_and_repairs_run_out() -> None:
    same = [mc("Same question?") for _ in range(5)]
    script = (
        Script()
        .add("test.generate", {"objectives": ["o"], "questions": same})
        .add("test.repair", {"objectives": ["o"], "questions": same[:4]})
        .add("test.repair", {"objectives": ["o"], "questions": same[:4]})
    )
    with pytest.raises(JobFailed) as excinfo:
        await _pipeline(script, Solver()).run(CONFIG, {MC: 5}, _ctx())
    assert excinfo.value.kind == "generation_failed"


def _theory() -> FinalQuestion:
    return FinalQuestion(
        type=QuestionType.THEORETICAL,
        objective="Explain why gradient descent decreases f",
        stem="Why does a small step against the gradient decrease f?",
        reference_answer="f(x - eta g) ~ f(x) - eta |g|^2 < f(x).",
        rubric=["Uses the first-order approximation", "Gets -eta |g|^2 < 0"],
    )


def _point(number: int, present: bool) -> dict[str, Any]:
    return {"rubric_number": number, "evidence": None, "present": present}


async def test_the_judge_numbers_rubric_points_as_it_sees_them() -> None:
    # Joint run, item 5: the rubric is shown "1. 2." and the model answered 1..N, while the
    # code expected 0-based indexes: every theoretical answer failed to grade.
    script = Script().add(
        "test.judge",
        {"points": [_point(2, False), _point(1, True)], "justification": "You missed one."},
    )
    handler = TheoreticalHandler(PromptLibrary(), None, FakeLLM("test.judge", script))
    grade = await handler.grade(_theory(), AnswerIn(text="Linear approximation..."))
    assert grade.is_correct is False
    assert grade.judge_points == [
        {"rubric_index": 0, "evidence": None, "present": True},
        {"rubric_index": 1, "evidence": None, "present": False},
    ]
    prompt = script.prompts["test.judge"][0]
    assert "1. Uses the first-order approximation" in prompt.messages[-1].content


async def test_the_judge_must_decide_every_point_once() -> None:
    zero_based = {"points": [_point(0, True), _point(1, True)], "justification": "x"}
    script = Script().add("test.judge", zero_based, zero_based)
    handler = TheoreticalHandler(PromptLibrary(), None, FakeLLM("test.judge", script))
    with pytest.raises(LLMBadOutput):
        await handler.grade(_theory(), AnswerIn(text="..."))

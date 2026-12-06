"""`QuestionTypeHandler` strategies (docs/backend.md §6.5, B8; test-pipeline.md §4 step 3, §5,
§8.4-§8.6). Verification, grading and the "correct answer" text all branch on the type; one
handler per type keeps each type's rules together.
"""

import asyncio
import math
import random
from typing import Any, Protocol, Self

from pydantic import BaseModel, Field, model_validator

from app.domain.enums import QuestionType
from app.domain.numeric import REL_TOL, abs_tol_for, format_key, is_close, parse_number
from app.llm.schema import register
from app.llm.types import LLM
from app.pipelines.test.generate import McDraft, NumericalDraft, QuestionDraft, TheoreticalDraft
from app.prompts.library import PromptLibrary
from app.sandbox.client import SandboxClient

LETTERS = "ABCD"


class FinalQuestion(BaseModel):
    """A verified question with its key, as stored in `test_questions` (§3.4)."""

    type: QuestionType
    objective: str
    stem: str
    options: list[str] | None = None
    correct_index: int | None = None
    distractor_notes: list[str] | None = None
    solution_code: str | None = None
    answer_value: float | None = None
    decimals: int | None = None
    abs_tol: float | None = None
    rel_tol: float | None = None
    reference_answer: str | None = None
    rubric: list[str] | None = None


class Verdict(BaseModel):
    ok: bool
    reason: str | None = None
    question: FinalQuestion | None = None  # with the key, when ok


class AnswerIn(BaseModel):
    """The learner's stored answer (`test_answers`), or None when unanswered."""

    choice_index: int | None = None
    text: str | None = None


class Grade(BaseModel):
    is_correct: bool
    judge_points: list[dict[str, Any]] | None = None
    judge_justification: str | None = None


# --- LLM outputs -------------------------------------------------------------------------------


@register
class McCheck(BaseModel):
    work: str
    option_is_correct: list[bool]
    issues: str | None

    @model_validator(mode="after")
    def _four(self) -> Self:
        if len(self.option_is_correct) != 4:
            raise ValueError("option_is_correct needs 4 entries")
        return self


@register
class TheoryCheck(BaseModel):
    answerable: bool
    answerable_reason: str | None
    reference_ok: bool
    reference_reason: str | None
    rubric_ok: bool
    rubric_reason: str | None


class JudgePoint(BaseModel):
    # The number the judge sees in <rubric> ("1. ..."), not a 0-based index: asked for an index
    # while it reads "1., 2.", the model answered 1..N and every theoretical grading failed
    # (joint run, item 5). Code converts it to the stored 0-based `rubric_index`.
    rubric_number: int = Field(description="The point's number in <rubric> (1 = the first).")
    evidence: str | None
    present: bool


@register
class Judgement(BaseModel):
    points: list[JudgePoint]
    justification: str


# --- the protocol and its three handlers ------------------------------------------------------


class QuestionTypeHandler(Protocol):
    async def verify(self, draft: QuestionDraft, explanation: str) -> Verdict: ...

    async def grade(self, question: FinalQuestion, answer: AnswerIn | None) -> Grade: ...

    def correct_answer_text(self, question: FinalQuestion) -> str: ...

    def answer_text(self, question: FinalQuestion, answer: AnswerIn | None) -> str: ...


def numbered(items: list[str]) -> str:
    return "\n".join(f"{i + 1}. {item}" for i, item in enumerate(items))


class MultipleChoiceHandler:
    """Key check: P3 solves without the key, options in random order (§8.4). Grading: code."""

    def __init__(self, prompts: PromptLibrary, solver: LLM | None, rng: random.Random) -> None:
        self.prompts = prompts
        self.solver = solver
        self.rng = rng

    async def verify(self, draft: QuestionDraft, explanation: str) -> Verdict:
        assert isinstance(draft, McDraft)
        if self.solver is None:
            raise RuntimeError("the MC solver is needed for verification")
        order = list(range(4))
        self.rng.shuffle(order)  # shown position -> original index
        prompt = self.prompts.render(
            "test",
            "mc_solver",
            explanation_markdown=explanation,
            stem=draft.stem,
            options="\n".join(f"{pos}: {draft.options[orig]}" for pos, orig in enumerate(order)),
        )
        check = await self.solver.generate_structured(prompt, McCheck)
        correct = [order[pos] for pos, flag in enumerate(check.option_is_correct) if flag]
        if check.issues and check.issues.strip():
            return Verdict(ok=False, reason=f"solver: {check.issues.strip()}")
        if len(correct) != 1:
            shown = [str(i) for i in correct] or ["none"]
            return Verdict(ok=False, reason=f"solver: correct options are {', '.join(shown)}")
        if correct[0] != draft.correct_index:
            return Verdict(
                ok=False,
                reason=f"solver chose option {correct[0]}, the key is {draft.correct_index}",
            )
        notes = iter(draft.distractor_notes)
        aligned = ["" if i == draft.correct_index else next(notes, "") for i in range(4)]
        return Verdict(
            ok=True,
            question=FinalQuestion(
                type=QuestionType.MULTIPLE_CHOICE,
                objective=draft.objective,
                stem=draft.stem,
                options=list(draft.options),
                correct_index=draft.correct_index,
                distractor_notes=aligned,
            ),
        )

    async def grade(self, question: FinalQuestion, answer: AnswerIn | None) -> Grade:
        if answer is None or answer.choice_index is None:
            return Grade(is_correct=False)
        return Grade(is_correct=answer.choice_index == question.correct_index)

    def correct_answer_text(self, question: FinalQuestion) -> str:
        assert question.options is not None and question.correct_index is not None
        return f"{LETTERS[question.correct_index]}) {question.options[question.correct_index]}"

    def answer_text(self, question: FinalQuestion, answer: AnswerIn | None) -> str:
        if answer is None or answer.choice_index is None or question.options is None:
            return "I did not answer this question."
        index = answer.choice_index
        if not 0 <= index < len(question.options):
            return "I did not answer this question."
        return f"{LETTERS[index]}) {question.options[index]}"


class NumericalHandler:
    """Key check: run `solution_code` in the sandbox; its result becomes the key (§4 step 3).
    Grading: parse the input, tolerance rule (§5)."""

    def __init__(self, sandbox: SandboxClient | None) -> None:
        self.sandbox = sandbox

    async def verify(self, draft: QuestionDraft, explanation: str) -> Verdict:
        assert isinstance(draft, NumericalDraft)
        if self.sandbox is None:
            raise RuntimeError("the sandbox is needed for verification")
        result = await self.sandbox.run_python(draft.solution_code)
        if not result.ok or result.value is None:
            error = result.error
            detail = f"{error.kind}: {error.message}" if error else "no result"
            return Verdict(ok=False, reason=f"solution_code failed in the sandbox ({detail})")
        value = float(result.value)
        if not math.isfinite(value):
            return Verdict(ok=False, reason="solution_code did not give a finite number")
        abs_tol = abs_tol_for(draft.decimals)
        if not is_close(draft.stated_answer, value, abs_tol):
            return Verdict(
                ok=False,
                reason=(
                    f"sandbox result {format_key(value, draft.decimals)} differs from the "
                    f"stated answer {draft.stated_answer}"
                ),
            )
        return Verdict(
            ok=True,
            question=FinalQuestion(
                type=QuestionType.NUMERICAL,
                objective=draft.objective,
                stem=draft.stem,
                solution_code=draft.solution_code,
                answer_value=value,
                decimals=draft.decimals,
                abs_tol=abs_tol,
                rel_tol=REL_TOL,
            ),
        )

    async def grade(self, question: FinalQuestion, answer: AnswerIn | None) -> Grade:
        if answer is None:
            return Grade(is_correct=False)
        value = parse_number(answer.text)
        if value is None or question.answer_value is None:
            return Grade(is_correct=False)  # unparseable input counts as wrong (§5)
        abs_tol = question.abs_tol if question.abs_tol is not None else 0.0
        rel_tol = question.rel_tol if question.rel_tol is not None else REL_TOL
        return Grade(is_correct=is_close(value, question.answer_value, abs_tol, rel_tol))

    def correct_answer_text(self, question: FinalQuestion) -> str:
        assert question.answer_value is not None
        key = format_key(question.answer_value, question.decimals)
        if question.decimals is None:
            return key
        return f"{key} (rounded to {question.decimals} decimal places)"

    def answer_text(self, question: FinalQuestion, answer: AnswerIn | None) -> str:
        if answer is None or not (answer.text or "").strip():
            return "I did not answer this question."
        return (answer.text or "").strip()


class TheoreticalHandler:
    """Key check: P4 (answerable, reference ok, rubric ok). Grading: P5, `correct` set by code
    as all points present (§8.6)."""

    def __init__(self, prompts: PromptLibrary, checker: LLM | None, judge: LLM | None) -> None:
        self.prompts = prompts
        self.checker = checker
        self.judge = judge

    async def verify(self, draft: QuestionDraft, explanation: str) -> Verdict:
        assert isinstance(draft, TheoreticalDraft)
        if self.checker is None:
            raise RuntimeError("the theory checker is needed for verification")
        rubric = [r.strip() for r in draft.rubric if r.strip()]
        prompt = self.prompts.render(
            "test",
            "theory_check",
            explanation_markdown=explanation,
            stem=draft.stem,
            reference_answer=draft.reference_answer,
            rubric=numbered(rubric),
        )
        check = await self.checker.generate_structured(prompt, TheoryCheck)
        reasons = []
        if not check.answerable:
            reasons.append(f"not answerable from the explanation ({check.answerable_reason})")
        if not check.reference_ok:
            reasons.append(f"reference answer not ok ({check.reference_reason})")
        if not check.rubric_ok:
            reasons.append(f"rubric not ok ({check.rubric_reason})")
        if reasons:
            return Verdict(ok=False, reason="; ".join(reasons))
        return Verdict(
            ok=True,
            question=FinalQuestion(
                type=QuestionType.THEORETICAL,
                objective=draft.objective,
                stem=draft.stem,
                reference_answer=draft.reference_answer,
                rubric=rubric,
            ),
        )

    async def grade(self, question: FinalQuestion, answer: AnswerIn | None) -> Grade:
        text = (answer.text or "").strip() if answer else ""
        if not text:
            return Grade(is_correct=False)  # unanswered: no grading call (§5)
        if self.judge is None:
            raise RuntimeError("the judge is needed for grading")
        rubric = question.rubric or []
        prompt = self.prompts.render(
            "test",
            "judge",
            stem=question.stem,
            reference_answer=question.reference_answer or "",
            rubric=numbered(rubric),
            learner_answer=text,
        )

        def covers_rubric(result: Judgement) -> None:
            numbers = sorted(p.rubric_number for p in result.points)
            if numbers != list(range(1, len(rubric) + 1)):
                raise ValueError("the judge must decide every rubric point exactly once")

        result = await self.judge.generate_structured(prompt, Judgement, covers_rubric)
        points = sorted(result.points, key=lambda p: p.rubric_number)
        return Grade(
            is_correct=all(p.present for p in points),
            judge_points=[
                {"rubric_index": p.rubric_number - 1, "evidence": p.evidence, "present": p.present}
                for p in points
            ],
            judge_justification=result.justification.strip(),
        )

    def correct_answer_text(self, question: FinalQuestion) -> str:
        return question.reference_answer or ""

    def answer_text(self, question: FinalQuestion, answer: AnswerIn | None) -> str:
        text = (answer.text or "").strip() if answer else ""
        return text or "I did not answer this question."


class HandlerSet:
    """The `question_types` registry for one job (the LLMs are bound to its learner)."""

    def __init__(
        self,
        prompts: PromptLibrary,
        *,
        sandbox: SandboxClient | None = None,
        solver: LLM | None = None,
        checker: LLM | None = None,
        judge: LLM | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self._handlers: dict[QuestionType, QuestionTypeHandler] = {
            QuestionType.MULTIPLE_CHOICE: MultipleChoiceHandler(
                prompts, solver, rng or random.Random()
            ),
            QuestionType.NUMERICAL: NumericalHandler(sandbox),
            QuestionType.THEORETICAL: TheoreticalHandler(prompts, checker, judge),
        }

    def __getitem__(self, kind: QuestionType | str) -> QuestionTypeHandler:
        return self._handlers[QuestionType(kind)]

    async def verify_all(self, drafts: list[QuestionDraft], explanation: str) -> list[Verdict]:
        """Per question, in parallel (§4 step 3)."""
        return list(await asyncio.gather(*(self[d.type].verify(d, explanation) for d in drafts)))

"""`TestGenerationPipeline` (docs/test-pipeline.md §4): plan the mix (done by the service, code),
generate, verify, repair up to 2 rounds, finalize (shuffle the MC options).

Every draft and every verification round is a saved stage, so *Retry* resumes from the failed
round without paying for the earlier calls again.
"""

import random

from pydantic import BaseModel

from app.domain.enums import QuestionType
from app.domain.errors import JobFailed
from app.jobs.context import JobContext
from app.llm.types import LLM
from app.pipelines.test.generate import GeneratedTest, QuestionDraft, TestConfig, TestGenerator
from app.pipelines.test.question_types import FinalQuestion, HandlerSet
from app.pipelines.test.verify import DuplicateDetector

REPAIR_ROUNDS = 2
GENERATION_FAILED = "Some questions kept failing the automatic checks. Try again."


class Slot(BaseModel):
    """One of the 5 places of the test: a verified question, or the last failure."""

    question: FinalQuestion | None = None
    stem: str | None = None
    reason: str | None = None
    type: QuestionType


class Round(BaseModel):
    slots: list[Slot]


class FinalTest(BaseModel):
    questions: list[FinalQuestion]


class TestGenerationPipeline:
    __test__ = False

    def __init__(
        self,
        *,
        generator: TestGenerator,
        handlers: HandlerSet,
        generator_llm: LLM,
        repair_llm: LLM,
        rng: random.Random | None = None,
    ) -> None:
        self.generator = generator
        self.handlers = handlers
        self.llm = generator_llm
        self.repair_llm = repair_llm
        self.rng = rng or random.Random()

    async def run(
        self, config: TestConfig, counts: dict[QuestionType, int], ctx: JobContext
    ) -> list[FinalQuestion]:
        draft = await ctx.stage(
            "test.draft.0",
            GeneratedTest,
            lambda: self.generator.generate(self.llm, config, counts),
        )
        current = await ctx.stage(
            "test.verified.0", Round, lambda: self._verify(config, [], draft.questions)
        )
        for round_no in range(1, REPAIR_ROUNDS + 1):
            failed = [s for s in current.slots if s.question is None]
            if not failed:
                break
            previous = current

            async def repair(previous: Round = previous) -> GeneratedTest:
                kept = [s.question.stem for s in previous.slots if s.question is not None]
                failed_now = [s for s in previous.slots if s.question is None]
                repair_counts: dict[QuestionType, int] = {}
                for slot in failed_now:
                    repair_counts[slot.type] = repair_counts.get(slot.type, 0) + 1
                return await self.generator.repair(
                    self.repair_llm,
                    config,
                    repair_counts,
                    kept,
                    [(s.stem or "", s.reason or "") for s in failed_now],
                )

            replacement = await ctx.stage(f"test.draft.{round_no}", GeneratedTest, repair)
            kept_slots = [s for s in previous.slots if s.question is not None]
            current = await ctx.stage(
                f"test.verified.{round_no}",
                Round,
                lambda kept_slots=kept_slots, replacement=replacement: self._verify(
                    config, kept_slots, replacement.questions
                ),
            )
        if any(s.question is None for s in current.slots):
            raise JobFailed("generation_failed", GENERATION_FAILED)
        final = await ctx.stage(
            "test.final", FinalTest, lambda: self._finalize([s.question for s in current.slots])
        )
        return final.questions

    async def _verify(
        self, config: TestConfig, kept: list[Slot], drafts: list[QuestionDraft]
    ) -> Round:
        duplicates = DuplicateDetector(config.earlier_stems)
        for slot in kept:
            assert slot.question is not None
            duplicates.keep(slot.question.stem)
        verdicts = await self.handlers.verify_all(drafts, config.explanation_md)
        slots = list(kept)
        for draft, verdict in zip(drafts, verdicts, strict=True):
            duplicate = duplicates.reason(draft.stem)
            if duplicate is not None:
                slots.append(Slot(type=QuestionType(draft.type), stem=draft.stem, reason=duplicate))
            elif not verdict.ok:
                slots.append(
                    Slot(type=QuestionType(draft.type), stem=draft.stem, reason=verdict.reason)
                )
            else:
                duplicates.keep(draft.stem)
                slots.append(Slot(type=QuestionType(draft.type), question=verdict.question))
        return Round(slots=slots)

    async def _finalize(self, questions: list[FinalQuestion | None]) -> FinalTest:
        """Step 5: shuffle the MC options and remap the key (§4)."""
        final: list[FinalQuestion] = []
        for question in questions:
            assert question is not None
            if question.type == QuestionType.MULTIPLE_CHOICE:
                assert question.options is not None and question.correct_index is not None
                order = list(range(len(question.options)))
                self.rng.shuffle(order)
                notes = question.distractor_notes or [""] * len(order)
                question = question.model_copy(
                    update={
                        "options": [question.options[i] for i in order],
                        "distractor_notes": [notes[i] for i in order],
                        "correct_index": order.index(question.correct_index),
                    }
                )
            final.append(question)
        return FinalTest(questions=final)

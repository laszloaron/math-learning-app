"""`TestService` (docs/backend.md §3.4, §6.6; test-pipeline.md; US-25 - US-31).

- `open` is the only way to get the questions, and they come from `v_test_question_public`
  (answer secrecy). `not_started` → `in_progress` in **both** modes; a practice test already
  `in_progress` is continued; an exam already `in_progress` was left: 409, and it is evaluated.
- Answers are saved while the learner works (`PUT /answers`); `leave` (the beacon) saves them,
  then a practice test stays `in_progress` and an exam is evaluated. `ExamWatcher` evaluates an
  exam with no heartbeat for 60 s.
- The result (`TestResult`, with the keys) exists only for `evaluated` tests.
"""

import random
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.db.models import Job, Test, TestAnswer, TestQuestion, utcnow
from app.db.uow import UnitOfWork, UnitOfWorkFactory
from app.db.views import TestQuestionPublic, TestSummary
from app.domain import transitions
from app.domain.enums import (
    Difficulty,
    JobKind,
    JobStatus,
    ModelPanel,
    QuestionType,
    TestMode,
    TestStatus,
)
from app.domain.errors import EXPLANATION_FIRST, Conflict, Invalid, InvalidState, NotFound
from app.domain.test_mix import plan_mix
from app.events.bus import test_updated, topic_updated
from app.jobs.context import JobContext
from app.jobs.runner import JobRunner, mark_failed, requeue
from app.llm.factory import LLMFactory
from app.pipelines.test.evaluate import TestEvaluationPipeline
from app.pipelines.test.generate import TestConfig, TestGenerator
from app.pipelines.test.pipeline import TestGenerationPipeline
from app.pipelines.test.question_types import AnswerIn, FinalQuestion, HandlerSet
from app.prompts.library import PromptLibrary
from app.sandbox.client import SandboxClient
from app.services.models import ModelService

MAX_ANSWER_CHARS = 4000
EXAM_LEFT = "You left this exam, so it is being evaluated. Open the result when it is ready."
NOT_EVALUATED = "The test has not been evaluated yet."
NOT_OPEN = "The test is not in progress."


@dataclass
class AnswerUpdate:
    question_id: int
    choice_index: int | None = None
    text: str | None = None


@dataclass
class TestForTaking:
    __test__ = False

    id: int
    topic_id: int
    mode: str
    status: str
    questions: list[TestQuestionPublic]
    answers: dict[int, TestAnswer]


@dataclass
class ResultItem:
    question: TestQuestion
    answer: TestAnswer | None
    answer_text: str
    correct_answer: str
    is_correct: bool


@dataclass
class TestResult:
    __test__ = False

    id: int
    topic_id: int
    mode: str
    difficulty: str
    score: int
    evaluated_at: datetime | None
    items: list[ResultItem]


@dataclass
class TestListItem:
    __test__ = False

    summary: TestSummary
    error: str | None


@dataclass
class ExplainMessage:
    topic_id: int
    content: str
    display_text: str


def final_question(q: TestQuestion) -> FinalQuestion:
    return FinalQuestion(
        type=QuestionType(q.type),
        objective=q.objective,
        stem=q.stem,
        options=q.options,
        correct_index=q.correct_index,
        distractor_notes=q.distractor_notes,
        solution_code=q.solution_code,
        answer_value=q.answer_value,
        decimals=q.decimals,
        abs_tol=q.abs_tol,
        rel_tol=q.rel_tol,
        reference_answer=q.reference_answer,
        rubric=q.rubric,
    )


def answer_in(a: TestAnswer | None) -> AnswerIn | None:
    return None if a is None else AnswerIn(choice_index=a.choice_index, text=a.text)


class TestService:
    __test__ = False

    def __init__(
        self,
        *,
        uow: UnitOfWorkFactory,
        runner: JobRunner,
        factory: LLMFactory,
        models: ModelService,
        prompts: PromptLibrary,
        sandbox: SandboxClient,
        now: Any = utcnow,
    ) -> None:
        self.uow = uow
        self.runner = runner
        self.factory = factory
        self.models = models
        self.prompts = prompts
        self.sandbox = sandbox
        self.now = now
        self.generator = TestGenerator(prompts)
        self.display_handlers = HandlerSet(prompts)  # no LLM: answer texts only

    # --- list, create (US-25, US-26) ----------------------------------------------------------

    async def list_tests(self, user_id: int, topic_id: int) -> list[TestListItem]:
        async with self.uow.read() as uow:
            if await uow.topics.get(user_id, topic_id) is None:
                raise NotFound("No such topic.")
            items = []
            for summary in await uow.tests.summaries(user_id, topic_id):
                items.append(
                    TestListItem(summary, await self._error(uow, summary.id, summary.status))
                )
            return items

    async def item(self, user_id: int, test_id: int) -> TestListItem:
        async with self.uow.read() as uow:
            test = await uow.tests.get(user_id, test_id)
            summary = await uow.tests.summary(test_id) if test else None
            if test is None or summary is None:
                raise NotFound("No such test.")
            return TestListItem(summary, await self._error(uow, test_id, summary.status))

    @staticmethod
    async def _error(uow: UnitOfWork, test_id: int, status: str) -> str | None:
        kind = {
            TestStatus.GENERATION_FAILED: JobKind.TEST_GENERATION,
            TestStatus.EVALUATION_FAILED: JobKind.TEST_EVALUATION,
        }.get(TestStatus(status))
        if kind is None:
            return None
        job = await uow.jobs.for_test(test_id, kind)
        return job.error_message if job else None

    async def create(
        self,
        user_id: int,
        topic_id: int,
        *,
        question_types: list[QuestionType],
        mode: TestMode,
        difficulty: Difficulty,
        user_prompt: str | None,
        model: str,
    ) -> TestListItem:
        types = list(dict.fromkeys(question_types))
        if not types:
            raise Invalid("Select at least one question type.")
        await self.models.check_model(user_id, model)
        async with self.uow.write() as uow:
            topic = await uow.topics.get(user_id, topic_id)
            if topic is None:
                raise NotFound("No such topic.")
            if not topic.explanation_unlocked:
                raise InvalidState(EXPLANATION_FIRST)
            test = Test(
                topic_id=topic_id,
                mode=mode,
                difficulty=difficulty,
                question_types=[str(t) for t in types],
                user_prompt=user_prompt,
                status=TestStatus.GENERATING,
                model=model,
                prompt_version=self.prompts.version("test"),
            )
            uow.tests.add(test)
            await uow.flush()
            job = Job(
                kind=JobKind.TEST_GENERATION,
                topic_id=topic_id,
                test_id=test.id,
                status=JobStatus.QUEUED,
                stage_outputs={},
            )
            uow.jobs.add(job)
            uow.publish(test_updated(user_id, test.id, topic_id))
            uow.publish(topic_updated(user_id, topic_id))
            await uow.commit()
        self.runner.submit(job.id, JobKind.TEST_GENERATION)
        await self.models.remember(user_id, ModelPanel.TEST, model)
        return await self.item(user_id, test.id)

    # --- taking a test (US-27 - US-29) --------------------------------------------------------

    async def open(self, user_id: int, test_id: int) -> TestForTaking:
        start_evaluation = False
        async with self.uow.write() as uow:
            test = await self._test(uow, user_id, test_id)
            if test.status == TestStatus.NOT_STARTED:
                test.status = TestStatus.IN_PROGRESS
                test.last_heartbeat_at = self.now()
                uow.publish(test_updated(user_id, test.id, test.topic_id))
            elif test.status == TestStatus.IN_PROGRESS:
                if test.mode == TestMode.EXAM:
                    start_evaluation = True  # leaving the page ended the exam (US-29)
                else:
                    test.last_heartbeat_at = self.now()  # practice: Continue
            else:
                raise InvalidState(NOT_OPEN)
            questions = list(await uow.tests.public_questions(test_id))
            answers = await uow.tests.answers(test_id)
            await uow.commit()
            taking = TestForTaking(
                test.id, test.topic_id, str(test.mode), str(test.status), questions, answers
            )
        if start_evaluation:
            await self._start_evaluation(user_id, test_id)
            raise Conflict(EXAM_LEFT)
        return taking

    async def _test(self, uow: UnitOfWork, user_id: int, test_id: int) -> Test:
        test = await uow.tests.get(user_id, test_id)
        if test is None:
            raise NotFound("No such test.")
        return test

    async def save_answers(self, user_id: int, test_id: int, updates: list[AnswerUpdate]) -> None:
        async with self.uow.write() as uow:
            test = await self._test(uow, user_id, test_id)
            if test.status != TestStatus.IN_PROGRESS:
                raise InvalidState(NOT_OPEN)
            await self._apply_answers(uow, test, updates)
            test.last_heartbeat_at = self.now()
            await uow.commit()

    async def _apply_answers(
        self, uow: UnitOfWork, test: Test, updates: list[AnswerUpdate]
    ) -> None:
        questions = {q.id: q for q in await uow.tests.questions_with_keys(test.id)}
        for update in updates:
            question = questions.get(update.question_id)
            if question is None:
                raise Invalid("The answer is for a question of another test.")
            text = (update.text or "").strip() or None
            choice = update.choice_index
            if question.type == QuestionType.MULTIPLE_CHOICE:
                text = None
                if choice is not None and not 0 <= choice <= 3:
                    raise Invalid("Choose one of the 4 options.")
            else:
                choice = None
            if text is not None and len(text) > MAX_ANSWER_CHARS:
                raise Invalid(f"An answer can have at most {MAX_ANSWER_CHARS} characters.")
            existing = await uow.tests.answer(question.id)
            if choice is None and text is None:
                # A cleared answer deletes the row: "unanswered" has one meaning (§3.4).
                if existing is not None:
                    await uow.tests.delete_answer(question.id)
                continue
            if existing is None:
                uow.tests.add_answer(
                    TestAnswer(question_id=question.id, choice_index=choice, text=text)
                )
            else:
                existing.choice_index = choice
                existing.text = text

    async def heartbeat(self, user_id: int, test_id: int) -> None:
        async with self.uow.write() as uow:
            test = await self._test(uow, user_id, test_id)
            if test.status == TestStatus.IN_PROGRESS:
                test.last_heartbeat_at = self.now()
                await uow.commit()

    async def leave(self, user_id: int, test_id: int, updates: list[AnswerUpdate]) -> None:
        """The page is closing (sendBeacon): save; practice stays, an exam is evaluated."""
        async with self.uow.write() as uow:
            test = await self._test(uow, user_id, test_id)
            if test.status != TestStatus.IN_PROGRESS:
                return  # a late beacon after evaluation: nothing to do
            await self._apply_answers(uow, test, updates)
            mode = test.mode
            await uow.commit()
        if mode == TestMode.EXAM:
            await self._start_evaluation(user_id, test_id)

    async def evaluate(
        self, user_id: int, test_id: int, updates: list[AnswerUpdate] | None = None
    ) -> TestListItem:
        if updates:
            await self.save_answers(user_id, test_id, updates)
        await self._start_evaluation(user_id, test_id)
        return await self.item(user_id, test_id)

    async def _start_evaluation(self, user_id: int, test_id: int) -> None:
        async with self.uow.write() as uow:
            test = await self._test(uow, user_id, test_id)
            if test.status not in (TestStatus.IN_PROGRESS, TestStatus.EVALUATION_FAILED):
                if test.status in (TestStatus.EVALUATING, TestStatus.EVALUATED):
                    return  # already done or running (beacon + watcher + click)
                raise InvalidState(NOT_OPEN)
            transitions.check("test", test.status, TestStatus.EVALUATING)
            test.status = TestStatus.EVALUATING
            job = await uow.jobs.for_test(test_id, JobKind.TEST_EVALUATION)
            if job is None:
                job = Job(
                    kind=JobKind.TEST_EVALUATION,
                    topic_id=test.topic_id,
                    test_id=test_id,
                    status=JobStatus.QUEUED,
                    stage_outputs={},
                )
                uow.jobs.add(job)
            else:
                requeue(job)
            uow.publish(test_updated(user_id, test_id, test.topic_id))
            uow.publish(topic_updated(user_id, test.topic_id))
            await uow.commit()
        self.runner.submit(job.id, JobKind.TEST_EVALUATION)

    async def evaluate_abandoned(self, cutoff: datetime) -> int:
        """`ExamWatcher`: exams `in_progress` without a heartbeat since the cutoff."""
        async with self.uow.read() as uow:
            exams = list(await uow.tests.abandoned_exams(cutoff))
            owners = []
            for exam in exams:
                topic = await uow.topics.get_for_job(exam.topic_id)
                if topic is not None:
                    owners.append((topic.user_id, exam.id))
        for user_id, test_id in owners:
            await self._start_evaluation(user_id, test_id)
        return len(owners)

    async def retry(self, user_id: int, test_id: int) -> TestListItem:
        """A failed generation or a failed evaluation (the answers are kept)."""
        async with self.uow.read() as uow:
            test = await self._test(uow, user_id, test_id)
            status, topic_id = test.status, test.topic_id
            topic = await uow.topics.get(user_id, topic_id)
            unlocked = bool(topic and topic.explanation_unlocked)
        if status == TestStatus.EVALUATION_FAILED:
            await self._start_evaluation(user_id, test_id)
            return await self.item(user_id, test_id)
        if status != TestStatus.GENERATION_FAILED:
            raise InvalidState("Only a failed test can be retried.")
        if not unlocked:
            raise InvalidState(EXPLANATION_FIRST)
        async with self.uow.write() as uow:
            test = await self._test(uow, user_id, test_id)
            transitions.check("test", test.status, TestStatus.GENERATING)
            test.status = TestStatus.GENERATING
            job = await uow.jobs.for_test(test_id, JobKind.TEST_GENERATION)
            assert job is not None
            requeue(job)
            uow.publish(test_updated(user_id, test_id, topic_id))
            uow.publish(topic_updated(user_id, topic_id))
            await uow.commit()
        self.runner.submit(job.id, JobKind.TEST_GENERATION)
        return await self.item(user_id, test_id)

    # --- result and Explain (US-30, US-31) ----------------------------------------------------

    async def result(self, user_id: int, test_id: int) -> TestResult:
        async with self.uow.read() as uow:
            test = await self._test(uow, user_id, test_id)
            if test.status != TestStatus.EVALUATED:
                raise InvalidState(NOT_EVALUATED)
            questions = list(await uow.tests.questions_with_keys(test_id))
            answers = await uow.tests.answers(test_id)
        items = []
        for q in questions:
            handler = self.display_handlers[q.type]
            final = final_question(q)
            answer = answers.get(q.id)
            items.append(
                ResultItem(
                    question=q,
                    answer=answer,
                    answer_text=handler.answer_text(final, answer_in(answer)),
                    correct_answer=handler.correct_answer_text(final),
                    is_correct=bool(answer and answer.is_correct),
                )
            )
        return TestResult(
            id=test.id,
            topic_id=test.topic_id,
            mode=str(test.mode),
            difficulty=str(test.difficulty),
            score=test.score or 0,
            evaluated_at=test.evaluated_at,
            items=items,
        )

    async def explain_message(self, user_id: int, question_id: int) -> ExplainMessage:
        """T1 (test-pipeline.md §8.7): the full text the Q&A model gets."""
        async with self.uow.read() as uow:
            found = await uow.tests.question_for_user(user_id, question_id)
            if found is None:
                raise NotFound("No such question.")
            question, test = found
            if test.status != TestStatus.EVALUATED:
                raise InvalidState(NOT_EVALUATED)
            answer = await uow.tests.answer(question_id)
        handler = self.display_handlers[question.type]
        final = final_question(question)
        options = None
        if question.type == QuestionType.MULTIPLE_CHOICE and question.options:
            options = " ".join(f"{'ABCD'[i]}) {o}" for i, o in enumerate(question.options))
        justification = missing = None
        if question.type == QuestionType.THEORETICAL and answer is not None:
            justification = answer.judge_justification
            rubric = question.rubric or []
            absent = [
                rubric[p["rubric_index"]]
                for p in (answer.judge_points or [])
                if not p.get("present") and 0 <= p.get("rubric_index", -1) < len(rubric)
            ]
            missing = "; ".join(absent) or "none"
        content = self.prompts.text(
            "test",
            "explain_message",
            stem=question.stem,
            options=options,
            answer=handler.answer_text(final, answer_in(answer)),
            correct_answer=handler.correct_answer_text(final),
            justification=justification,
            missing_points=missing,
        )
        return ExplainMessage(
            topic_id=test.topic_id,
            content=content.strip(),
            display_text=f"Explain question {question.position + 1}",
        )

    # --- the job handlers ---------------------------------------------------------------------

    async def run_generation(self, ctx: JobContext) -> None:
        async with self.uow.read() as uow:
            job = await uow.jobs.get(ctx.job_id)
            assert job is not None and job.test_id is not None
            test = await uow.tests.get_for_job(job.test_id)
            topic = await uow.topics.get_for_job(job.topic_id)
            if test is None or topic is None:
                return
            earlier = await uow.tests.count_for_topic(topic.id, exclude_id=test.id)
            config = TestConfig(
                title=topic.title,
                detail_level=topic.detail_level,
                explanation_md=topic.explanation_md or "",
                difficulty=test.difficulty,
                user_prompt=test.user_prompt,
                earlier_stems=await uow.tests.earlier_stems(topic.id, test.id),
            )
            types = [QuestionType(t) for t in test.question_types]
            user_id, test_id, model = topic.user_id, test.id, test.model
        counts = plan_mix(types, earlier)
        rng = random.Random()
        handlers = HandlerSet(
            self.prompts,
            sandbox=self.sandbox,
            solver=await self.factory.for_step(user_id, "test.mc_solver"),
            checker=await self.factory.for_step(user_id, "test.theory_check"),
            rng=rng,
        )
        pipeline = TestGenerationPipeline(
            generator=self.generator,
            handlers=handlers,
            generator_llm=await self.factory.for_step(user_id, "test.generate", model),
            repair_llm=await self.factory.for_step(user_id, "test.repair", model),
            rng=rng,
        )
        questions = await pipeline.run(config, counts, ctx)
        async with self.uow.write() as uow:
            test = await uow.tests.get_for_job(test_id)
            if test is None:
                return
            transitions.check("test", test.status, TestStatus.NOT_STARTED)
            # Written once, at Finalize (§3.4).
            for position, q in enumerate(questions):
                uow.tests.add_question(
                    TestQuestion(
                        test_id=test_id,
                        position=position,
                        type=q.type,
                        objective=q.objective,
                        stem=q.stem,
                        options=q.options,
                        correct_index=q.correct_index,
                        distractor_notes=q.distractor_notes,
                        solution_code=q.solution_code,
                        answer_value=q.answer_value,
                        decimals=q.decimals,
                        abs_tol=q.abs_tol,
                        rel_tol=q.rel_tol,
                        reference_answer=q.reference_answer,
                        rubric=q.rubric,
                    )
                )
            test.status = TestStatus.NOT_STARTED
            uow.publish(test_updated(user_id, test_id, test.topic_id))
            uow.publish(topic_updated(user_id, test.topic_id))
            await uow.commit()

    async def run_evaluation(self, ctx: JobContext) -> None:
        async with self.uow.read() as uow:
            job = await uow.jobs.get(ctx.job_id)
            assert job is not None and job.test_id is not None
            test = await uow.tests.get_for_job(job.test_id)
            topic = await uow.topics.get_for_job(job.topic_id)
            if test is None or topic is None:
                return
            rows = list(await uow.tests.questions_with_keys(test.id))
            answers = {
                qid: AnswerIn(choice_index=a.choice_index, text=a.text)
                for qid, a in (await uow.tests.answers(test.id)).items()
            }
            user_id, test_id = topic.user_id, test.id
        needs_judge = any(
            q.type == QuestionType.THEORETICAL and (answers.get(q.id) or AnswerIn()).text
            for q in rows
        )
        judge = await self.factory.for_step(user_id, "test.judge") if needs_judge else None
        pipeline = TestEvaluationPipeline(HandlerSet(self.prompts, judge=judge))
        grades = await pipeline.run([(q.id, final_question(q)) for q in rows], answers, ctx)
        async with self.uow.write() as uow:
            test = await uow.tests.get_for_job(test_id)
            if test is None:
                return
            transitions.check("test", test.status, TestStatus.EVALUATED)
            stored = await uow.tests.answers(test_id)
            for graded in grades.grades:
                answer = stored.get(graded.question_id)
                if answer is None:
                    continue  # unanswered: no row, counts as wrong (US-29)
                answer.is_correct = graded.grade.is_correct
                answer.judge_points = graded.grade.judge_points
                answer.judge_justification = graded.grade.judge_justification
            test.score = grades.score
            test.status = TestStatus.EVALUATED
            test.evaluated_at = self.now()
            uow.publish(test_updated(user_id, test_id, test.topic_id))
            uow.publish(topic_updated(user_id, test.topic_id))
            await uow.commit()

    async def failed(self, job_id: int, kind: str, message: str) -> None:
        async with self.uow.write() as uow:
            job = await uow.jobs.get(job_id)
            if job is None or job.test_id is None:
                return
            mark_failed(job, message)
            test = await uow.tests.get_for_job(job.test_id)
            topic = await uow.topics.get_for_job(job.topic_id)
            if test is not None:
                if kind == JobKind.TEST_GENERATION and test.status == TestStatus.GENERATING:
                    test.status = TestStatus.GENERATION_FAILED
                elif kind == JobKind.TEST_EVALUATION and test.status == TestStatus.EVALUATING:
                    test.status = TestStatus.EVALUATION_FAILED
            if topic is not None and test is not None:
                uow.publish(test_updated(topic.user_id, test.id, topic.id))
                uow.publish(topic_updated(topic.user_id, topic.id))
            await uow.commit()


class GenerationHandler:
    """`JobHandler` adapters: one service, two job kinds."""

    def __init__(self, service: TestService) -> None:
        self.service = service

    async def run(self, ctx: JobContext) -> None:
        await self.service.run_generation(ctx)

    async def failed(self, job_id: int, kind: str, message: str) -> None:
        await self.service.failed(job_id, kind, message)


class EvaluationHandler(GenerationHandler):
    async def run(self, ctx: JobContext) -> None:
        await self.service.run_evaluation(ctx)

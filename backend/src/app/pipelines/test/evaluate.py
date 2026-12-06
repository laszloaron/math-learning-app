"""`TestEvaluationPipeline` (docs/test-pipeline.md §5): MC and numerical by code, theoretical by
the judge (P5), in parallel. Unanswered questions are wrong without a call. The answers were
saved before the evaluation started, so a failed evaluation never loses them.
"""

import asyncio

from pydantic import BaseModel

from app.jobs.context import JobContext
from app.pipelines.test.question_types import AnswerIn, FinalQuestion, Grade, HandlerSet


class GradedQuestion(BaseModel):
    question_id: int
    grade: Grade


class Grades(BaseModel):
    grades: list[GradedQuestion]

    @property
    def score(self) -> int:
        return sum(1 for g in self.grades if g.grade.is_correct)


class TestEvaluationPipeline:
    __test__ = False

    def __init__(self, handlers: HandlerSet) -> None:
        self.handlers = handlers

    async def run(
        self,
        questions: list[tuple[int, FinalQuestion]],
        answers: dict[int, AnswerIn],
        ctx: JobContext,
    ) -> Grades:
        async def grade_all() -> Grades:
            grades = await asyncio.gather(
                *(self.handlers[q.type].grade(q, answers.get(qid)) for qid, q in questions)
            )
            return Grades(
                grades=[
                    GradedQuestion(question_id=qid, grade=grade)
                    for (qid, _), grade in zip(questions, grades, strict=True)
                ]
            )

        return await ctx.stage("test.grades", Grades, grade_all)

"""`ExplanationPipeline` (docs/explanation-pipeline.md §1, backend.md §6.5): stages 1-3 of the
explanation job. Stage 0 runs before the job (`TopicValidator`).

Stage outputs are saved through `JobContext`, so *Retry* resumes from the failed stage: if
extraction failed, the explanation is not written again (§7).
"""

from pydantic import BaseModel

from app.domain.errors import JobFailed
from app.jobs.context import JobContext
from app.llm.types import LLM
from app.pipelines.explanation.checks import ExplanationChecker
from app.pipelines.explanation.write import ExplanationWriter, TopicInput
from app.pipelines.shared.concepts import Concept, ConceptExtractor

CHECKS_FAILED = "The explanation did not pass the automatic checks twice. Try again."


class LessonOutput(BaseModel):
    markdown: str


class PrerequisitesOutput(BaseModel):
    prerequisites: list[Concept]


class ExplanationResult(BaseModel):
    markdown: str
    prerequisites: list[Concept]


class ExplanationPipeline:
    def __init__(
        self,
        *,
        writer: ExplanationWriter,
        checker: ExplanationChecker,
        extractor: ConceptExtractor,
        writer_llm: LLM,
        extractor_llm: LLM,
    ) -> None:
        self.writer = writer
        self.checker = checker
        self.extractor = extractor
        self.writer_llm = writer_llm
        self.extractor_llm = extractor_llm

    async def run(
        self, data: TopicInput, existing_titles: list[str], ctx: JobContext
    ) -> ExplanationResult:
        async def write() -> LessonOutput:
            prompt, lesson = await self.writer.write(self.writer_llm, data)
            result = self.checker.check(lesson, data.detail_level)
            if result.ok:
                return LessonOutput(markdown=lesson)
            # One check-driven retry (§4); separate from the provider retries.
            lesson = await self.writer.rewrite(self.writer_llm, prompt, lesson, result.errors)
            if self.checker.check(lesson, data.detail_level).ok:
                return LessonOutput(markdown=lesson)
            raise JobFailed("checks_failed", CHECKS_FAILED)

        lesson = await ctx.stage("explanation.write", LessonOutput, write)

        async def extract() -> PrerequisitesOutput:
            concepts = await self.extractor.extract(
                self.extractor_llm,
                text=lesson.markdown,
                title=data.title,
                existing_titles=existing_titles,
                variant="lesson",
            )
            return PrerequisitesOutput(prerequisites=concepts)

        prerequisites = await ctx.stage("explanation.extract", PrerequisitesOutput, extract)
        return ExplanationResult(
            markdown=lesson.markdown, prerequisites=prerequisites.prerequisites
        )

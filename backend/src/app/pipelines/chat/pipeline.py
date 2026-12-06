"""`ChatAnswerPipeline` (docs/backend.md §6.5, §6.6 "Chat question"): generate the answer, then
extract the concepts it relies on (the Q&A variant of the concept extractor), excluding the
skipped concepts, the learner's existing topics and this topic's prerequisites marked known.

The answer is generated **before** the concept check, so the check reads the answer the learner
will get (US-35); the service holds it when concepts are found.
"""

from pydantic import BaseModel

from app.jobs.context import JobContext
from app.llm.types import LLM
from app.pipelines.chat.answer import ChatAnswerer
from app.pipelines.chat.history import ChatInput
from app.pipelines.shared.concepts import Concept, ConceptExtractor


class AnswerOutput(BaseModel):
    text: str


class ConceptsOutput(BaseModel):
    concepts: list[Concept]


class ChatResult(BaseModel):
    answer: str
    concepts: list[Concept]


class ChatAnswerPipeline:
    def __init__(
        self,
        *,
        answerer: ChatAnswerer,
        extractor: ConceptExtractor,
        answer_llm: LLM,
        extractor_llm: LLM,
    ) -> None:
        self.answerer = answerer
        self.extractor = extractor
        self.answer_llm = answer_llm
        self.extractor_llm = extractor_llm

    async def run(self, data: ChatInput, ctx: JobContext) -> ChatResult:
        async def answer() -> AnswerOutput:
            return AnswerOutput(text=await self.answerer.answer(self.answer_llm, data))

        answered = await ctx.stage("chat.answer", AnswerOutput, answer)

        async def extract() -> ConceptsOutput:
            concepts = await self.extractor.extract(
                self.extractor_llm,
                text=answered.text,
                title=data.title,
                existing_titles=data.existing_titles,
                exclude_keys=set(data.exclude_keys),
                variant="chat",
            )
            return ConceptsOutput(concepts=concepts)

        extracted = await ctx.stage("chat.extract", ConceptsOutput, extract)
        return ChatResult(answer=answered.text, concepts=extracted.concepts)

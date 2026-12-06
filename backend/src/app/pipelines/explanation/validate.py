"""Stage 0, `TopicValidator` (docs/explanation-pipeline.md §2, §9.1). Runs before the topic is
created, outside any transaction (backend.md B6); no job."""

from typing import Literal

from pydantic import BaseModel, Field

from app.llm.schema import register
from app.llm.types import LLM
from app.prompts.library import PromptLibrary

MAX_TOPIC_CHARS = 200


@register
class ValidationResult(BaseModel):
    status: Literal["ok", "vague", "not_math"]
    title: str | None
    clarifying_question: str | None
    suggestions: list[str] = Field(json_schema_extra={"maxItems": 5})


def check_fields(result: ValidationResult) -> None:
    """§9.1: `ok` needs a title; the others need a question and at least 3 suggestions.
    A mismatch counts as a schema error (retried once by `StepLLM`)."""
    if result.status == "ok":
        if not (result.title and result.title.strip()):
            raise ValueError("status ok without a title")
    else:
        if not (result.clarifying_question and result.clarifying_question.strip()):
            raise ValueError(f"status {result.status} without a clarifying question")
        if len([s for s in result.suggestions if s.strip()]) < 3:
            raise ValueError(f"status {result.status} with fewer than 3 suggestions")


class TopicValidator:
    def __init__(self, prompts: PromptLibrary) -> None:
        self.prompts = prompts

    async def validate(self, llm: LLM, topic_text: str) -> ValidationResult:
        prompt = self.prompts.render("explanation", "validate", topic_text=topic_text.strip())
        result = await llm.generate_structured(prompt, ValidationResult, check_fields)
        if result.status == "ok":
            assert result.title is not None
            return result.model_copy(update={"title": " ".join(result.title.split())})
        suggestions = [" ".join(s.split()) for s in result.suggestions if s.strip()][:5]
        return result.model_copy(update={"suggestions": suggestions})

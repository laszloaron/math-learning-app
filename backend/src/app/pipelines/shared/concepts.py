"""`ConceptExtractor` (docs/explanation-pipeline.md §5, §9.4; backend.md §6.5): one class used by
two pipelines. Stage 3 finds a lesson's prerequisites; the Q&A pipeline finds the concepts an
answer relies on (US-35). The `variant` selects the system prompt; the call, the schema and the
post-processing are shared: dedupe by `match_key`, drop the own title and `exclude_keys`, cap
at 10.
"""

from typing import Literal

from pydantic import BaseModel, Field

from app.domain.titles import match_key
from app.llm.schema import register
from app.llm.types import LLM
from app.prompts.library import PromptLibrary

MAX_CONCEPTS = 10
MAX_EXISTING_TITLES = 200

Variant = Literal["lesson", "chat"]


class ExtractedConcept(BaseModel):
    title: str
    reason: str


@register
class ConceptList(BaseModel):
    # The cap is in the schema for the providers that enforce it, and cut again in code
    # (explanation-pipeline.md §5), so a longer list is not a schema error.
    prerequisites: list[ExtractedConcept] = Field(json_schema_extra={"maxItems": MAX_CONCEPTS})


class Concept(BaseModel):
    title: str
    reason: str
    match_key: str


class ConceptExtractor:
    def __init__(self, prompts: PromptLibrary) -> None:
        self.prompts = prompts

    def prompt_version(self, variant: Variant) -> str:
        return self.prompts.version("explanation" if variant == "lesson" else "chat")

    async def extract(
        self,
        llm: LLM,
        *,
        text: str,
        title: str,
        existing_titles: list[str],
        exclude_keys: set[str] | None = None,
        variant: Variant = "lesson",
    ) -> list[Concept]:
        pipeline = "explanation" if variant == "lesson" else "chat"
        existing = existing_titles[:MAX_EXISTING_TITLES]
        prompt = self.prompts.render(
            pipeline,
            "extract",
            title=title,
            existing_topics="\n".join(existing) if existing else "none",
            explanation_md=text,
            text=text,
        )
        result = await llm.generate_structured(prompt, ConceptList)
        return clean(result.prerequisites, title, exclude_keys or set())


def clean(items: list[ExtractedConcept], own_title: str, exclude_keys: set[str]) -> list[Concept]:
    seen = {match_key(own_title), *exclude_keys}
    concepts: list[Concept] = []
    for item in items:
        title = " ".join(item.title.split())
        key = match_key(title)
        if not key or key in seen:
            continue
        seen.add(key)
        concepts.append(Concept(title=title, reason=item.reason.strip(), match_key=key))
        if len(concepts) == MAX_CONCEPTS:
            break
    return concepts

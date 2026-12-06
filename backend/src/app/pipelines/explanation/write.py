"""Stage 1, `ExplanationWriter` (docs/explanation-pipeline.md §3, §9.2, §9.3)."""

from pydantic import BaseModel

from app.domain.enums import DetailLevel
from app.llm.types import LLM, Prompt
from app.prompts.library import PromptLibrary, Raw

_DETAIL_BLOCK = {
    DetailLevel.FROM_THE_BEGINNING: "detail_from_the_beginning",
    DetailLevel.REFRESH: "detail_refresh",
}


class TopicInput(BaseModel):
    title: str
    detail_level: DetailLevel
    user_prompt: str | None = None
    # Always empty in v1 (explanation-pipeline.md §8).
    reference_context: str | None = None


def clean_lesson(text: str) -> str:
    """The model sometimes wraps the whole lesson in a ```markdown fence; unwrap it."""
    stripped = text.strip()
    if stripped.startswith("```") and stripped.endswith("```"):
        first_newline = stripped.find("\n")
        if first_newline != -1:
            stripped = stripped[first_newline + 1 : -3].strip()
    return stripped


class ExplanationWriter:
    def __init__(self, prompts: PromptLibrary) -> None:
        self.prompts = prompts

    def prompt(self, data: TopicInput) -> Prompt:
        block = self.prompts.text("explanation", _DETAIL_BLOCK[data.detail_level])
        return self.prompts.render(
            "explanation",
            "write",
            detail_level_block=Raw(block.strip()),
            title=data.title,
            user_prompt=data.user_prompt,
            reference_context=data.reference_context,
        )

    async def write(self, llm: LLM, data: TopicInput) -> tuple[Prompt, str]:
        prompt = self.prompt(data)
        return prompt, clean_lesson(await llm.generate(prompt))

    async def rewrite(self, llm: LLM, prompt: Prompt, failed: str, errors: list[str]) -> str:
        """§9.3: continue the same conversation with the check errors."""
        retry = self.prompts.text("explanation", "write_retry.user", check_errors="\n".join(errors))
        return clean_lesson(await llm.generate(prompt.continued(failed, retry)))

"""LLM types (docs/architecture.md §5, backend.md §5)."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal, Protocol, TypeVar

from pydantic import BaseModel

Role = Literal["user", "assistant"]
Effort = Literal["minimal", "low", "medium", "high"]


class Message(BaseModel):
    role: Role
    content: str


class Prompt(BaseModel):
    system: str
    messages: list[Message]
    # The prompt set that produced it; logged in `llm_calls` (backend.md §3.8).
    version: str | None = None

    def continued(self, assistant: str, user: str) -> "Prompt":
        """The same conversation plus a reply and a new user message (the check-driven retries
        of explanation-pipeline.md §9.3 and video-pipeline.md V1r/V2r)."""
        messages = [
            *self.messages,
            Message(role="assistant", content=assistant),
            Message(role="user", content=user),
        ]
        return Prompt(system=self.system, messages=messages, version=self.version)


@dataclass(frozen=True)
class GenerationSettings:
    """First guesses from the pipeline docs' "Generation settings" tables. The provider sends
    only what the model accepts (`temperature` or `reasoning_effort`, architecture.md §5)."""

    temperature: float | None = None
    reasoning_effort: Effort | None = None
    max_output_tokens: int = 2000


@dataclass
class Usage:
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass
class RawResult:
    text: str
    usage: Usage = field(default_factory=Usage)
    finish_reason: str | None = None


T = TypeVar("T", bound=BaseModel)


class LLM(Protocol):
    """What a pipeline sees: one step, the model already chosen (architecture.md §5).
    `StepLLM` in production, `FakeLLM` in the tests."""

    step: str

    async def generate(self, prompt: Prompt) -> str: ...

    async def generate_structured(
        self, prompt: Prompt, schema: type[T], check: Callable[[T], None] | None = None
    ) -> T: ...

"""Test doubles (docs/backend.md §8): no test calls a real model or the real sandbox.

- `FakeLLM`: scripted responses for one step. A response is a string (plain output), a dict or
  a model (structured output), or an exception to raise. Every prompt is recorded.
- `FakeFactory`: stands in for `LLMFactory.for_step`; one script per step name, shared by every
  `FakeLLM` it hands out, so a test scripts a whole pipeline run up front.
- `FakeSandbox`: implements the `SandboxClient` protocol with scripted results.
"""

import base64
from collections import defaultdict, deque
from collections.abc import Callable
from typing import Any, TypeVar, cast

from pydantic import BaseModel

from app.llm.errors import LLMBadOutput, LLMError, LLMNoKey
from app.llm.factory import LLMFactory
from app.llm.types import Prompt
from app.sandbox.client import (
    AssembleResult,
    LatexResult,
    LessonApi,
    PythonResult,
    Quality,
    RenderResult,
    SceneFile,
)

T = TypeVar("T", bound=BaseModel)
Response = str | dict[str, Any] | BaseModel | Exception


class Script:
    def __init__(self) -> None:
        self.responses: dict[str, deque[Response]] = defaultdict(deque)
        self.prompts: dict[str, list[Prompt]] = defaultdict(list)

    def add(self, step: str, *responses: Response) -> "Script":
        self.responses[step].extend(responses)
        return self

    def next(self, step: str) -> Response:
        queue = self.responses[step]
        if not queue:
            raise AssertionError(f"FakeLLM: no scripted response left for step {step!r}")
        return queue.popleft()

    def left(self, step: str) -> int:
        return len(self.responses[step])


class FakeLLM:
    def __init__(self, step: str, script: Script | None = None) -> None:
        self.step = step
        self.script = script or Script()

    def add(self, *responses: Response) -> "FakeLLM":
        self.script.add(self.step, *responses)
        return self

    @property
    def prompts(self) -> list[Prompt]:
        return self.script.prompts[self.step]

    async def generate(self, prompt: Prompt) -> str:
        self.prompts.append(prompt)
        response = self.script.next(self.step)
        if isinstance(response, Exception):
            raise response
        assert isinstance(response, str), f"step {self.step}: expected a string response"
        return response

    async def generate_structured(
        self, prompt: Prompt, schema: type[T], check: Callable[[T], None] | None = None
    ) -> T:
        # Like StepLLM: a schema or check error is retried once, then LLMBadOutput.
        for attempt in range(2):
            self.prompts.append(prompt)
            response = self.script.next(self.step)
            if isinstance(response, Exception):
                raise response
            data = response.model_dump() if isinstance(response, BaseModel) else response
            try:
                result = schema.model_validate(data)
                if check is not None:
                    check(result)
                return result
            except ValueError:
                if attempt == 1:
                    raise LLMBadOutput() from None
        raise AssertionError("unreachable")


TEST_KEY = "sk-test-SECRET-key-0000"


class FakeKeyClient:
    def __init__(self, ids: list[str], error: LLMError | None = None) -> None:
        self.ids = ids
        self.error = error

    async def list_models(self) -> list[str]:
        if self.error is not None:
            raise self.error
        return list(self.ids)


class FakeFactory:
    """`for_step` hands out scripted `FakeLLM`s; `key_for`/`for_key` serve the model list.
    A user in `no_key` has no saved key (`LLMNoKey`)."""

    def __init__(self, script: Script | None = None, model_ids: list[str] | None = None) -> None:
        self.script = script or Script()
        self.model_ids = model_ids or ["gpt-5-nano", "gpt-5-mini", "gpt-5"]
        self.no_key: set[int] = set()
        self.models: list[tuple[str, str | None]] = []
        self.list_error: LLMError | None = None  # raised by the key client's `list_models`

    async def for_step(self, user_id: int, step: str, model: str | None = None) -> FakeLLM:
        if user_id in self.no_key:
            raise LLMNoKey()
        self.models.append((step, model))
        return FakeLLM(step, self.script)

    async def key_for(self, user_id: int) -> tuple[str, str]:
        if user_id in self.no_key:
            raise LLMNoKey()
        return "openai", TEST_KEY

    def for_key(self, provider: str, key: str) -> FakeKeyClient:
        return FakeKeyClient(self.model_ids, self.list_error)

    async def close(self) -> None:
        return None

    def as_factory(self) -> LLMFactory:
        return cast(LLMFactory, self)


VIDEO_BYTES = b"\x00\x00\x00\x18ftypmp42fake-video"


class FakeSandbox:
    def __init__(self) -> None:
        self.python: deque[PythonResult] = deque()
        self.renders: deque[RenderResult] = deque()
        self.latex_ok = True
        self.calls: list[str] = []
        self.healthy = True

    async def run_python(self, code: str, timeout_s: float = 10) -> PythonResult:
        self.calls.append("python")
        if self.python:
            return self.python.popleft()
        return PythonResult(ok=True, value=1.0)

    async def check_latex(self, formulas: list[str]) -> list[LatexResult]:
        self.calls.append("latex")
        return [LatexResult(ok=self.latex_ok) for _ in formulas]

    async def render_scene(
        self, code: str, storyboard: dict[str, Any], quality: Quality, seed: int
    ) -> RenderResult:
        self.calls.append(f"render:{quality}")
        if self.renders:
            return self.renders.popleft()
        return rendered_ok()

    async def assemble(self, scenes: list[SceneFile]) -> AssembleResult:
        self.calls.append("assemble")
        return AssembleResult(
            ok=True,
            video_b64=base64.b64encode(VIDEO_BYTES).decode("ascii"),
            srt="1\n00:00:00,000 --> 00:00:01,000\nHi\n",
            duration_s=12.0 * len(scenes),
        )

    async def lesson_api(self) -> LessonApi:
        return LessonApi(lesson_version="0.1.0+test", manim_version="0.22.0", api_doc="API")

    async def health(self) -> bool:
        return self.healthy

    async def close(self) -> None:
        return None


def rendered_ok() -> RenderResult:
    return RenderResult(
        ok=True,
        video_b64=base64.b64encode(VIDEO_BYTES).decode("ascii"),
        srt="1\n00:00:00,000 --> 00:00:01,000\nHi\n",
        duration_s=12.0,
        step_end_times=[4.0, 8.0, 12.0],
    )

"""The per-scene render-and-fix loop (video-pipeline.md steps 3-5): code checks before any
render, fixes after a failed render, one code regeneration, the final render, resume from the
stored code. `FakeSandbox` stands in for the renders."""

from typing import Any

from app.pipelines.video.codegen import SceneCoder
from app.pipelines.video.render import SceneRenderer, SceneWork
from app.pipelines.video.state import SceneDescription
from app.prompts.library import PromptLibrary
from app.sandbox.client import LessonApi, RenderResult, SceneError
from tests.fakes import FakeLLM, FakeSandbox, Script

GOOD = """```python
from manim import *
from lesson import *


class GeneratedScene(LessonScene):
    def construct(self):
        with self.step(0):
            self.wait(1)
        with self.step(1):
            self.wait(1)
```"""
WRONG_STEPS = GOOD.replace("self.step(1)", "self.step(2)")
STORYBOARD = SceneDescription.model_validate(
    {
        "steps": [
            {
                "narration": f"Step {i}.",
                "duration": 4.0,
                "add": [],
                "change": [],
                "remove": [],
                "animation": "wait",
                "focus": "",
            }
            for i in range(2)
        ]
    }
)


class Store:
    def __init__(self) -> None:
        self.events: list[tuple[str, Any]] = []

    async def scene_attempt(
        self, index: int, code: str, code_attempts: int, fix_attempts: int, error: str | None
    ) -> None:
        self.events.append(("attempt", (code_attempts, fix_attempts, (error or "")[:12])))

    async def scene_rendered(
        self,
        index: int,
        code: str,
        code_attempts: int,
        fix_attempts: int,
        video: bytes,
        srt: str | None,
    ) -> None:
        self.events.append(("rendered", (code_attempts, fix_attempts)))

    async def scene_failed(self, index: int, error: str) -> None:
        self.events.append(("failed", error[:12]))


def _renderer(script: Script, sandbox: FakeSandbox, store: Store) -> SceneRenderer:
    lesson = sandbox_lesson()
    return SceneRenderer(
        coder=SceneCoder(PromptLibrary(), lesson),
        sandbox=sandbox,
        code_llm=FakeLLM("video.code", script),
        fix_llm=FakeLLM("video.fix", script),
        store=store,
    )


def sandbox_lesson() -> LessonApi:
    return LessonApi(lesson_version="0.1.0+test", manim_version="0.22.0", api_doc="API")


def _failed(kind: str = "runtime") -> RenderResult:
    return RenderResult(ok=False, error=SceneError(kind=kind, message="NameError: x", line=8))


def _work(**kwargs: Any) -> SceneWork:
    return SceneWork(index=0, start_state=[], storyboard=STORYBOARD, **kwargs)


async def test_first_code_renders() -> None:
    script = Script().add("video.code", GOOD)
    sandbox, store = FakeSandbox(), Store()
    assert await _renderer(script, sandbox, store).run(_work())
    assert sandbox.calls == ["render:draft", "render:final"]
    assert store.events == [("rendered", (1, 0))]


async def test_static_check_fails_before_any_render_then_fix() -> None:
    script = Script().add("video.code", WRONG_STEPS).add("video.fix", GOOD)
    sandbox, store = FakeSandbox(), Store()
    assert await _renderer(script, sandbox, store).run(_work())
    assert sandbox.calls == ["render:draft", "render:final"]  # only the fixed code rendered
    assert store.events[0][0] == "attempt" and store.events[-1] == ("rendered", (1, 1))


async def test_failed_draft_is_fixed_with_the_report() -> None:
    script = Script().add("video.code", GOOD).add("video.fix", GOOD)
    sandbox, store = FakeSandbox(), Store()
    sandbox.renders.append(_failed())
    assert await _renderer(script, sandbox, store).run(_work())
    fix_prompt = script.prompts["video.fix"][0].messages[-1].content
    assert "NameError" in fix_prompt


async def test_regenerates_once_then_fails() -> None:
    # 2 code versions x (1 + 3 fixes) renders, all failing.
    script = Script().add("video.code", GOOD, GOOD).add("video.fix", *[GOOD] * 6)
    sandbox, store = FakeSandbox(), Store()
    sandbox.renders.extend(_failed() for _ in range(8))
    assert not await _renderer(script, sandbox, store).run(_work())
    assert store.events[-1][0] == "failed"
    assert script.left("video.code") == 0 and script.left("video.fix") == 0
    # The second version's prompt lists the first version's errors.
    second = script.prompts["video.code"][1].messages[-1].content
    assert "NameError" in second


async def test_resume_uses_the_stored_code() -> None:
    script = Script()  # no LLM call expected
    sandbox, store = FakeSandbox(), Store()
    stored = GOOD.removeprefix("```python\n").removesuffix("```")  # as the store keeps it
    work = _work(code=stored, code_attempts=1, fix_attempts=2)
    assert await _renderer(script, sandbox, store).run(work)
    assert store.events == [("rendered", (1, 2))]

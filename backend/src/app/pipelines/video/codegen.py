"""Steps 3-4, `SceneCoder` (docs/video-pipeline.md V3, V4). The code comes back as one fenced
Python block, never inside JSON (design principle 3). V4 is a new call each time, not a
continued conversation."""

from app.llm.types import LLM, Prompt
from app.pipelines.video.state import SceneDescription, SceneObject
from app.pipelines.video.storyboard import objects_json
from app.prompts.library import PromptLibrary, Raw
from app.sandbox.client import LessonApi


class SceneCoder:
    def __init__(self, prompts: PromptLibrary, lesson: LessonApi) -> None:
        self.prompts = prompts
        self.lesson = lesson

    def _fixed(self) -> dict[str, object]:
        return {
            "manim_version": Raw(self.lesson.manim_version),
            "helper_api": Raw(self.lesson.api_doc.strip()),
        }

    def code_prompt(
        self, start: list[SceneObject], description: SceneDescription, previous_errors: list[str]
    ) -> Prompt:
        return self.prompts.render(
            "video",
            "code",
            **self._fixed(),
            start_state=objects_json(start),
            scene_description=description.model_dump_json(),
            previous_errors="\n".join(previous_errors),
        )

    def fix_prompt(
        self,
        start: list[SceneObject],
        description: SceneDescription,
        code: str,
        error_kind: str,
        report: str,
        previous_errors: list[str],
    ) -> Prompt:
        return self.prompts.render(
            "video",
            "fix",
            **self._fixed(),
            start_state=objects_json(start),
            scene_description=description.model_dump_json(),
            code=code,
            error_kind=error_kind,
            report=report,
            previous_errors="\n".join(previous_errors) or "none",
        )

    async def write(
        self,
        llm: LLM,
        start: list[SceneObject],
        description: SceneDescription,
        previous_errors: list[str],
    ) -> str:
        return await llm.generate(self.code_prompt(start, description, previous_errors))

    async def fix(
        self,
        llm: LLM,
        start: list[SceneObject],
        description: SceneDescription,
        code: str,
        error_kind: str,
        report: str,
        previous_errors: list[str],
    ) -> str:
        prompt = self.fix_prompt(start, description, code, error_kind, report, previous_errors)
        return await llm.generate(prompt)

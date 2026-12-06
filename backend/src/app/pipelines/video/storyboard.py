"""Step 2, `SceneDescriber` (docs/video-pipeline.md step 2, V2, V2r): one scene at a time, each
seeing the plan, the earlier storyboards and its start state (computed by code)."""

import json

from app.domain.errors import JobFailed
from app.llm.types import LLM
from app.pipelines.video.checks import StoryboardChecker, fit_narration
from app.pipelines.video.plan import VideoInput, VideoPlan
from app.pipelines.video.state import SceneDescription, SceneObject
from app.prompts.library import PromptLibrary

STORYBOARD_RETRIES = 2


def storyboard_failed(index: int) -> str:
    return f"The storyboard of scene {index + 1} did not pass the automatic checks. Try again."


def objects_json(objects: list[SceneObject]) -> str:
    return json.dumps([o.model_dump() for o in objects], ensure_ascii=False)


class SceneDescriber:
    def __init__(self, prompts: PromptLibrary, checker: StoryboardChecker) -> None:
        self.prompts = prompts
        self.checker = checker

    async def describe(
        self,
        llm: LLM,
        data: VideoInput,
        plan: VideoPlan,
        index: int,
        previous: list[SceneDescription],
        start: list[SceneObject],
    ) -> SceneDescription:
        entry = plan.scenes[index]
        prompt = self.prompts.render(
            "video",
            "storyboard",
            title=data.title,
            explanation_md=data.explanation_md,
            plan=plan.model_dump_json(),
            video_prompt=data.video_prompt,
            previous_scenes=(
                json.dumps([p.model_dump() for p in previous], ensure_ascii=False)
                if previous
                else "none"
            ),
            start_state=objects_json(start) if start else "empty",
            index=index,
            current_scene=entry.model_dump_json(),
        )
        description = await llm.generate_structured(prompt, SceneDescription)
        for attempt in range(STORYBOARD_RETRIES + 1):
            # Code fits fast narration first; the retry shows the model the fitted durations.
            description = fit_narration(description)
            errors = await self.checker.check(description, start, entry)
            if not errors:
                return description
            if attempt == STORYBOARD_RETRIES:
                break
            retry = self.prompts.text("video", "retry.user", check_errors="\n".join(errors))
            prompt = prompt.continued(description.model_dump_json(), retry)
            description = await llm.generate_structured(prompt, SceneDescription)
        raise JobFailed("storyboard_failed", storyboard_failed(index))

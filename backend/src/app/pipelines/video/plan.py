"""Step 1, `VideoPlanner` (docs/video-pipeline.md step 1, V1, V1r)."""

import re

from pydantic import BaseModel, Field

from app.domain.enums import DetailLevel
from app.domain.errors import JobFailed
from app.llm.schema import register
from app.llm.types import LLM
from app.prompts.library import PromptLibrary

MIN_SCENES, MAX_SCENES = 4, 8
MIN_SCENE_S, MAX_SCENE_S = 8, 30
MIN_TOTAL_S, MAX_TOTAL_S = 110, 130
PLAN_RETRIES = 1
PLAN_FAILED = "The video plan did not pass the automatic checks. Try again."

_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$", re.M)


class PlannedScene(BaseModel):
    title: str
    goal: str
    source_sections: list[str]
    visual_idea: str
    target_duration: int


@register
class VideoPlan(BaseModel):
    running_example: str | None
    scenes: list[PlannedScene] = Field(
        json_schema_extra={"minItems": MIN_SCENES, "maxItems": MAX_SCENES}
    )


class VideoInput(BaseModel):
    title: str
    detail_level: DetailLevel
    explanation_md: str
    video_prompt: str | None = None


def lesson_headings(markdown: str) -> set[str]:
    return {f"{m.group(1)} {m.group(2).strip()}" for m in _HEADING.finditer(markdown)}


def check_plan(plan: VideoPlan, lesson: str) -> list[str]:
    errors: list[str] = []
    n = len(plan.scenes)
    if not MIN_SCENES <= n <= MAX_SCENES:
        errors.append(f"The plan has {n} scenes; it must have {MIN_SCENES} to {MAX_SCENES}.")
    for i, scene in enumerate(plan.scenes):
        if not MIN_SCENE_S <= scene.target_duration <= MAX_SCENE_S:
            errors.append(
                f'Scene {i} ("{scene.title}") lasts {scene.target_duration} s; each scene must '
                f"last {MIN_SCENE_S} to {MAX_SCENE_S} s."
            )
    total = sum(s.target_duration for s in plan.scenes)
    if not MIN_TOTAL_S <= total <= MAX_TOTAL_S:
        errors.append(
            f"Durations add up to {total} s; they must add up to {MIN_TOTAL_S}-{MAX_TOTAL_S} s."
        )
    headings = lesson_headings(lesson)
    bare = {h.lstrip("#").strip() for h in headings}
    for i, scene in enumerate(plan.scenes):
        for section in scene.source_sections:
            text = section.strip()
            if text not in headings and text.lstrip("#").strip() not in bare:
                errors.append(
                    f'Scene {i}: "{text}" is not a heading of the lesson. Copy headings '
                    f"exactly, e.g. {sorted(headings)[0] if headings else '## Summary'}."
                )
    return errors


class VideoPlanner:
    def __init__(self, prompts: PromptLibrary) -> None:
        self.prompts = prompts

    async def plan(self, llm: LLM, data: VideoInput) -> VideoPlan:
        prompt = self.prompts.render(
            "video",
            "plan",
            title=data.title,
            detail_level=str(data.detail_level),
            explanation_md=data.explanation_md,
            video_prompt=data.video_prompt,
        )
        plan = await llm.generate_structured(prompt, VideoPlan)
        for _ in range(PLAN_RETRIES):
            errors = check_plan(plan, data.explanation_md)
            if not errors:
                return plan
            retry = self.prompts.text("video", "retry.user", check_errors="\n".join(errors))
            prompt = prompt.continued(plan.model_dump_json(), retry)
            plan = await llm.generate_structured(prompt, VideoPlan)
        if check_plan(plan, data.explanation_md):
            raise JobFailed("plan_failed", PLAN_FAILED)
        return plan

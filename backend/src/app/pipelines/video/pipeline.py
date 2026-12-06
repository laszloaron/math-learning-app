"""`VideoPipeline` (docs/video-pipeline.md steps 1-6; V5 is not in v1).

1. plan (V1, checks, 1 retry);
2. storyboards one after another (V2, checks, 2 retries each); code computes the start states;
3-5. per scene, in parallel: code, checks, draft render, fixes, one regeneration, final render;
6. assembly in the sandbox (ffmpeg, no re-encoding).

The plan and the scenes are stored through the `VideoStore` callback (the service), not as job
stage outputs: scenes are coded and rendered in parallel and each must be saved as soon as it is
done (backend.md §3.3). On *Retry* the pipeline gets the stored plan and scenes back and redoes
only what is missing or failed.
"""

import asyncio
import base64
from typing import Protocol

from pydantic import BaseModel

from app.domain.errors import JobFailed
from app.jobs.context import JobContext
from app.llm.types import LLM
from app.pipelines.video.plan import VideoInput, VideoPlan, VideoPlanner
from app.pipelines.video.render import SceneRenderer, SceneStore, SceneWork
from app.pipelines.video.state import SceneDescription, SceneObject, StateTracker
from app.pipelines.video.storyboard import SceneDescriber
from app.sandbox.client import SandboxClient, SceneFile

ASSEMBLY_FAILED = "The scenes could not be joined into one video ({reason}). Try again."


class StoredScene(BaseModel):
    index: int
    status: str  # SceneStatus
    start_state: list[SceneObject] | None = None
    storyboard: SceneDescription | None = None
    code: str | None = None
    code_attempts: int = 0
    fix_attempts: int = 0


class VideoStore(SceneStore, Protocol):
    async def save_plan(self, plan: VideoPlan) -> None:
        """Writes `videos.plan_json` and one `planned` scene row per plan entry."""
        ...

    async def save_storyboard(
        self, index: int, start_state: list[SceneObject], storyboard: SceneDescription
    ) -> None: ...

    async def scene_file(self, index: int) -> SceneFile: ...

    async def save_video(self, video: bytes, srt: str | None, duration_s: float | None) -> None: ...


class VideoResult(BaseModel):
    duration_s: float | None


def scenes_failed(failed: int, total: int) -> str:
    return (
        f"{failed} of {total} scenes could not be rendered. Retry redoes only those scenes; "
        "the finished ones are kept."
    )


class VideoPipeline:
    def __init__(
        self,
        *,
        planner: VideoPlanner,
        describer: SceneDescriber,
        renderer: SceneRenderer,
        sandbox: SandboxClient,
        plan_llm: LLM,
        storyboard_llm: LLM,
        store: VideoStore,
    ) -> None:
        self.planner = planner
        self.describer = describer
        self.renderer = renderer
        self.sandbox = sandbox
        self.plan_llm = plan_llm
        self.storyboard_llm = storyboard_llm
        self.store = store

    async def run(
        self,
        data: VideoInput,
        plan: VideoPlan | None,
        scenes: list[StoredScene],
        ctx: JobContext,
    ) -> VideoResult:
        # 1. plan
        if plan is None:
            await ctx.mark("video.plan")
            plan = await self.planner.plan(self.plan_llm, data)
            await self.store.save_plan(plan)
            scenes = [StoredScene(index=i, status="planned") for i in range(len(plan.scenes))]
        by_index = {s.index: s for s in scenes}

        # 2. storyboards, one after another; the start states are computed here
        await ctx.mark("video.storyboard")
        start: list[SceneObject] = []
        previous: list[SceneDescription] = []
        work: list[SceneWork] = []
        for i in range(len(plan.scenes)):
            stored = by_index.get(i) or StoredScene(index=i, status="planned")
            storyboard = stored.storyboard
            if storyboard is None:
                storyboard = await self.describer.describe(
                    self.storyboard_llm, data, plan, i, previous, start
                )
                await self.store.save_storyboard(i, start, storyboard)
            if stored.status != "rendered":
                work.append(
                    SceneWork(
                        index=i,
                        start_state=start,
                        storyboard=storyboard,
                        code=stored.code,
                        code_attempts=stored.code_attempts,
                        fix_attempts=stored.fix_attempts,
                    )
                )
            previous.append(storyboard)
            start = StateTracker.end_state(start, storyboard.steps)

        # 3-5. code, render, fix: scenes in parallel (the sandbox queue limits the renders)
        await ctx.mark("video.render")
        results = await asyncio.gather(*(self.renderer.run(w) for w in work))
        failed = sum(1 for ok in results if not ok)
        if failed:
            raise JobFailed("scenes_failed", scenes_failed(failed, len(plan.scenes)))

        # 6. assembly
        await ctx.mark("video.assemble")
        files = [await self.store.scene_file(i) for i in range(len(plan.scenes))]
        assembled = await self.sandbox.assemble(files)
        if not assembled.ok or not assembled.video_b64:
            # A deterministic failure (sandbox.md X3): fail with the reason, don't retry.
            reason = assembled.error or "no video returned"
            raise JobFailed("assembly_failed", ASSEMBLY_FAILED.format(reason=reason))
        video = base64.b64decode(assembled.video_b64)
        await self.store.save_video(video, assembled.srt, assembled.duration_s)
        return VideoResult(duration_s=assembled.duration_s)

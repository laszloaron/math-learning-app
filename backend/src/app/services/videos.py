"""`VideoService` (docs/backend.md §3.3, §6.6; US-11, US-19 - US-24).

- **One active video per learner, across all topics** ("active" = `queued` or `generating`).
  Checked inside the `BEGIN IMMEDIATE` transaction that inserts or restarts a video, so two
  requests can't both pass (§3.3). `ux_video_active` guards the per-topic case in the database.
- A video requested at setup (US-11) is `queued` with **no job row**; `start_queued` creates the
  job when the explanation is unlocked (§3.7).
- *Cancel* deletes the row and its folder; *Retry* redoes only the failed scenes, with fresh
  attempt counters, and keeps every finished scene.
"""

import logging
from dataclasses import dataclass
from typing import Any

from app.db.models import Job, Topic, Video, VideoScene
from app.db.uow import UnitOfWork, UnitOfWorkFactory
from app.domain import transitions
from app.domain.enums import JobKind, JobStatus, ModelPanel, SceneStatus, VideoStatus
from app.domain.errors import EXPLANATION_FIRST, Conflict, InvalidState, NotFound
from app.events.bus import topic_updated, video_updated
from app.jobs.context import JobContext
from app.jobs.runner import JobRunner, mark_failed, requeue
from app.llm.factory import LLMFactory
from app.pipelines.video.checks import StoryboardChecker
from app.pipelines.video.codegen import SceneCoder
from app.pipelines.video.pipeline import StoredScene, VideoPipeline
from app.pipelines.video.plan import VideoInput, VideoPlan, VideoPlanner
from app.pipelines.video.render import SceneRenderer
from app.pipelines.video.state import SceneDescription, SceneObject
from app.pipelines.video.storyboard import SceneDescriber
from app.prompts.library import PromptLibrary
from app.sandbox.client import SandboxClient, SceneFile
from app.services.media import MediaStore
from app.services.models import ModelService

log = logging.getLogger(__name__)

EXPLANATION_FAILED = "The explanation failed. Retry the video once the explanation is shown."
VIDEO_FILE = "video.mp4"  # the files in the video's media folder
SRT_FILE = "video.srt"
# The names in the public URLs (`GET /media/videos/{id}/{name}`, the router's `Literal`). The
# subtitles URL used the file name `video.srt`, which the route refuses (joint run, item 5).
MEDIA_NAMES = {"video.mp4": "file_path", "subtitles.srt": "srt_path"}


def busy_message(title: str) -> str:
    return f'A video for "{title}" is in progress. Wait for it to finish or cancel it first.'


@dataclass
class VideoView:
    id: int
    topic_id: int
    status: str
    user_prompt: str | None
    model: str
    duration_s: float | None
    created_at: Any
    error: str | None
    url: str | None
    subtitles_url: str | None


class VideoService:
    def __init__(
        self,
        *,
        uow: UnitOfWorkFactory,
        runner: JobRunner,
        media: MediaStore,
        models: ModelService,
        factory: LLMFactory,
        prompts: PromptLibrary,
        sandbox: SandboxClient,
    ) -> None:
        self.uow = uow
        self.runner = runner
        self.media = media
        self.models = models
        self.factory = factory
        self.prompts = prompts
        self.sandbox = sandbox

    # --- reads --------------------------------------------------------------------------------

    async def list_videos(self, user_id: int, topic_id: int) -> list[VideoView]:
        async with self.uow.read() as uow:
            if await uow.topics.get(user_id, topic_id) is None:
                raise NotFound("No such topic.")
            videos = await uow.videos.list_for_topic(user_id, topic_id)
            return [await self._view(uow, v) for v in videos]

    async def get(self, user_id: int, video_id: int) -> VideoView:
        async with self.uow.read() as uow:
            video = await uow.videos.get(user_id, video_id)
            if video is None:
                raise NotFound("No such video.")
            return await self._view(uow, video)

    async def _view(self, uow: UnitOfWork, video: Video) -> VideoView:
        error = None
        if video.status == VideoStatus.FAILED:
            job = await uow.jobs.for_video(video.id)
            error = job.error_message if job else None
        ready = video.status == VideoStatus.READY and video.file_path is not None
        return VideoView(
            id=video.id,
            topic_id=video.topic_id,
            status=str(video.status),
            user_prompt=video.user_prompt,
            model=video.model,
            duration_s=video.duration_s,
            created_at=video.created_at,
            error=error,
            url=f"/media/videos/{video.id}/video.mp4" if ready else None,
            subtitles_url=(
                f"/media/videos/{video.id}/subtitles.srt" if ready and video.srt_path else None
            ),
        )

    async def media_path(self, user_id: int, video_id: int, name: str) -> str:
        """The stored relative path of a ready video's file, after the ownership check (B10)."""
        async with self.uow.read() as uow:
            video = await uow.videos.get(user_id, video_id)
        if video is None or video.status != VideoStatus.READY:
            raise NotFound("No such video.")
        column = MEDIA_NAMES.get(name)
        path: str | None = getattr(video, column) if column else None
        if path is None:
            raise NotFound("No such file.")
        return path

    # --- the one-video rule -------------------------------------------------------------------

    @staticmethod
    async def _ensure_none_active(
        uow: UnitOfWork, user_id: int, except_video: int | None = None
    ) -> None:
        active = await uow.videos.active_for_user(user_id)
        if active is not None and active[0].id != except_video:
            raise Conflict(busy_message(active[1]))

    async def queue_in(
        self, uow: UnitOfWork, user_id: int, topic: Topic, prompt: str | None, model: str
    ) -> Video:
        """US-11: inside `TopicService.create`'s transaction. A `queued` video, no job yet."""
        await self._ensure_none_active(uow, user_id)
        video = Video(
            topic_id=topic.id,
            user_prompt=prompt,
            status=VideoStatus.QUEUED,
            model=model,
            plan_json=None,
        )
        uow.videos.add(video)
        await uow.flush()
        uow.publish(video_updated(user_id, video.id, topic.id))
        return video

    # --- request, start, cancel, retry --------------------------------------------------------

    async def request(
        self, user_id: int, topic_id: int, prompt: str | None, model: str
    ) -> VideoView:
        await self.models.check_model(user_id, model)
        async with self.uow.write() as uow:
            topic = await uow.topics.get(user_id, topic_id)
            if topic is None:
                raise NotFound("No such topic.")
            if not topic.explanation_unlocked:
                raise InvalidState(EXPLANATION_FIRST)
            await self._ensure_none_active(uow, user_id)
            video = Video(
                topic_id=topic.id,
                user_prompt=prompt,
                status=VideoStatus.GENERATING,
                model=model,
                plan_json=None,
            )
            uow.videos.add(video)
            await uow.flush()
            job = Job(
                kind=JobKind.VIDEO,
                topic_id=topic.id,
                video_id=video.id,
                status=JobStatus.QUEUED,
                stage_outputs={},
            )
            uow.jobs.add(job)
            uow.publish(video_updated(user_id, video.id, topic.id))
            uow.publish(topic_updated(user_id, topic.id))
            await uow.commit()
            view = await self._view(uow, video)
        self.runner.submit(job.id, JobKind.VIDEO)
        await self.models.remember(user_id, ModelPanel.VIDEO, model)
        return view

    async def start_queued(self, topic_id: int) -> None:
        """Called by `TopicService._unlock` after its commit (US-11)."""
        async with self.uow.write() as uow:
            video = await uow.videos.queued_for_topic(topic_id)
            topic = await uow.topics.get_for_job(topic_id)
            if video is None or topic is None:
                return
            transitions.check("video", video.status, VideoStatus.GENERATING)
            video.status = VideoStatus.GENERATING
            job = await uow.jobs.for_video(video.id)
            if job is None:
                job = Job(
                    kind=JobKind.VIDEO,
                    topic_id=topic_id,
                    video_id=video.id,
                    status=JobStatus.QUEUED,
                    stage_outputs={},
                )
                uow.jobs.add(job)
            else:
                requeue(job)
            uow.publish(video_updated(topic.user_id, video.id, topic_id))
            uow.publish(topic_updated(topic.user_id, topic_id))
            await uow.commit()
        self.runner.submit(job.id, JobKind.VIDEO)

    async def fail_queued(self, uow: UnitOfWork, topic: Topic) -> None:
        """Inside the failed-explanation transaction: the queued video fails too, otherwise
        its loading sign would spin with nothing running (§6.6). The message lives on a job row
        (B1), which *Retry* then re-queues."""
        video = await uow.videos.queued_for_topic(topic.id)
        if video is None:
            return
        video.status = VideoStatus.FAILED
        job = Job(
            kind=JobKind.VIDEO,
            topic_id=topic.id,
            video_id=video.id,
            status=JobStatus.FAILED,
            stage_outputs={},
        )
        mark_failed(job, EXPLANATION_FAILED, "explanation_failed")
        uow.jobs.add(job)
        uow.publish(video_updated(topic.user_id, video.id, topic.id))

    async def cancel(self, user_id: int, video_id: int) -> None:
        async with self.uow.read() as uow:
            video = await uow.videos.get(user_id, video_id)
            if video is None:
                raise NotFound("No such video.")
            if video.status not in (VideoStatus.QUEUED, VideoStatus.GENERATING):
                raise InvalidState("Only a video in progress can be cancelled.")
            job_ids = await uow.jobs.active_ids_for_video(video_id)
        for job_id in job_ids:
            await self.runner.cancel(job_id)  # and await: no writes after the delete
        async with self.uow.write() as uow:
            video = await uow.videos.get(user_id, video_id)
            if video is None:
                return
            topic_id = video.topic_id
            await uow.videos.delete(video)
            uow.publish(video_updated(user_id, video_id, topic_id))
            uow.publish(topic_updated(user_id, topic_id))
            await uow.commit()
        await self.media.delete_video_dir(video_id)

    async def retry(self, user_id: int, video_id: int) -> VideoView:
        async with self.uow.write() as uow:
            video = await uow.videos.get(user_id, video_id)
            if video is None:
                raise NotFound("No such video.")
            topic = await uow.topics.get(user_id, video.topic_id)
            assert topic is not None
            if not topic.explanation_unlocked:
                raise InvalidState(EXPLANATION_FIRST)
            transitions.check("video", video.status, VideoStatus.GENERATING)
            await self._ensure_none_active(uow, user_id, except_video=video.id)
            video.status = VideoStatus.GENERATING
            for scene in await uow.videos.scenes(video.id):
                if scene.status == SceneStatus.FAILED:
                    # Fresh attempt counters; the storyboard is kept (video-pipeline.md step 4).
                    scene.status = (
                        SceneStatus.DESCRIBED if scene.storyboard_json else SceneStatus.PLANNED
                    )
                    scene.code = None
                    scene.code_attempts = 0
                    scene.fix_attempts = 0
                    scene.last_error = None
            job = await uow.jobs.for_video(video.id)
            if job is None:
                job = Job(
                    kind=JobKind.VIDEO,
                    topic_id=topic.id,
                    video_id=video.id,
                    status=JobStatus.QUEUED,
                    stage_outputs={},
                )
                uow.jobs.add(job)
            else:
                transitions.check("job", job.status, JobStatus.QUEUED)
                requeue(job)
            uow.publish(video_updated(user_id, video.id, topic.id))
            uow.publish(topic_updated(user_id, topic.id))
            await uow.commit()
            view = await self._view(uow, video)
        self.runner.submit(job.id, JobKind.VIDEO)
        return view

    # --- the job handler ----------------------------------------------------------------------

    async def run(self, ctx: JobContext) -> None:
        async with self.uow.read() as uow:
            job = await uow.jobs.get(ctx.job_id)
            assert job is not None and job.video_id is not None
            video = await uow.videos.get_for_job(job.video_id)
            topic = await uow.topics.get_for_job(job.topic_id)
            if video is None or topic is None:
                return
            rows = await uow.videos.scenes(video.id)
            scenes = [
                StoredScene(
                    index=r.idx,
                    status=str(r.status),
                    start_state=(
                        [SceneObject.model_validate(o) for o in r.start_state_json]
                        if r.start_state_json is not None
                        else None
                    ),
                    storyboard=(
                        SceneDescription.model_validate(r.storyboard_json)
                        if r.storyboard_json is not None
                        else None
                    ),
                    code=r.code,
                    code_attempts=r.code_attempts,
                    fix_attempts=r.fix_attempts,
                )
                for r in rows
            ]
            plan = VideoPlan.model_validate(video.plan_json) if video.plan_json else None
            user_id, video_id, model = topic.user_id, video.id, video.model
            data = VideoInput(
                title=topic.title,
                detail_level=topic.detail_level,
                explanation_md=topic.explanation_md or "",
                video_prompt=video.user_prompt,
            )
        lesson = await self.sandbox.lesson_api()
        async with self.uow.write() as uow:
            row = await uow.videos.get_for_job(video_id)
            if row is not None:
                row.prompt_version = (
                    f"{self.prompts.version('video')}+lesson.{lesson.lesson_version}"
                )
                await uow.commit()
        store = DbVideoStore(self.uow, self.media, video_id, topic.id, user_id)
        coder = SceneCoder(self.prompts, lesson)
        pipeline = VideoPipeline(
            planner=VideoPlanner(self.prompts),
            describer=SceneDescriber(self.prompts, StoryboardChecker(self.sandbox)),
            renderer=SceneRenderer(
                coder=coder,
                sandbox=self.sandbox,
                code_llm=await self.factory.for_step(user_id, "video.code", model),
                fix_llm=await self.factory.for_step(user_id, "video.fix", model),
                store=store,
            ),
            sandbox=self.sandbox,
            plan_llm=await self.factory.for_step(user_id, "video.plan", model),
            storyboard_llm=await self.factory.for_step(user_id, "video.storyboard", model),
            store=store,
        )
        await pipeline.run(data, plan, scenes, ctx)
        async with self.uow.write() as uow:
            row = await uow.videos.get_for_job(video_id)
            if row is None:
                return
            transitions.check("video", row.status, VideoStatus.READY)
            row.status = VideoStatus.READY
            uow.publish(video_updated(user_id, video_id, row.topic_id))
            uow.publish(topic_updated(user_id, row.topic_id))
            await uow.commit()

    async def failed(self, job_id: int, kind: str, message: str) -> None:
        async with self.uow.write() as uow:
            job = await uow.jobs.get(job_id)
            if job is None or job.video_id is None:
                return
            mark_failed(job, message)
            video = await uow.videos.get_for_job(job.video_id)
            topic = await uow.topics.get_for_job(job.topic_id)
            if video is not None and video.status != VideoStatus.FAILED:
                video.status = VideoStatus.FAILED
            if topic is not None:
                uow.publish(video_updated(topic.user_id, job.video_id, topic.id))
                uow.publish(topic_updated(topic.user_id, topic.id))
            await uow.commit()


class DbVideoStore:
    """The pipeline's `VideoStore` (backend.md §6.5): each call is its own short transaction;
    files go to the media volume before the row points at them."""

    def __init__(
        self, uow: UnitOfWorkFactory, media: MediaStore, video_id: int, topic_id: int, user_id: int
    ) -> None:
        self.uow = uow
        self.media = media
        self.video_id = video_id
        self.topic_id = topic_id
        self.user_id = user_id

    async def save_plan(self, plan: VideoPlan) -> None:
        async with self.uow.write() as uow:
            video = await uow.videos.get_for_job(self.video_id)
            if video is None:
                return
            video.plan_json = plan.model_dump(mode="json")
            for scene in await uow.videos.scenes(self.video_id):
                await uow.session.delete(scene)
            await uow.flush()
            for i in range(len(plan.scenes)):
                uow.videos.add_scene(
                    VideoScene(
                        video_id=self.video_id,
                        idx=i,
                        status=SceneStatus.PLANNED,
                        start_state_json=None,
                        storyboard_json=None,
                    )
                )
            await uow.commit()

    async def save_storyboard(
        self, index: int, start_state: list[SceneObject], storyboard: SceneDescription
    ) -> None:
        async with self.uow.write() as uow:
            scene = await uow.videos.scene(self.video_id, index)
            if scene is None:
                return
            scene.start_state_json = [o.model_dump() for o in start_state]
            scene.storyboard_json = storyboard.model_dump(mode="json")
            scene.status = SceneStatus.DESCRIBED
            await uow.commit()

    async def scene_attempt(
        self, index: int, code: str, code_attempts: int, fix_attempts: int, error: str | None
    ) -> None:
        async with self.uow.write() as uow:
            scene = await uow.videos.scene(self.video_id, index)
            if scene is None:
                return
            scene.code = code
            scene.code_attempts = code_attempts
            scene.fix_attempts = fix_attempts
            scene.last_error = error
            scene.status = SceneStatus.CODED
            await uow.commit()

    async def scene_rendered(
        self,
        index: int,
        code: str,
        code_attempts: int,
        fix_attempts: int,
        video: bytes,
        srt: str | None,
    ) -> None:
        path = await self.media.write_file(self.video_id, f"scenes/scene_{index}.mp4", video)
        if srt is not None:
            await self.media.write_file(
                self.video_id, f"scenes/scene_{index}.srt", srt.encode("utf-8")
            )
        async with self.uow.write() as uow:
            scene = await uow.videos.scene(self.video_id, index)
            if scene is None:
                return
            scene.code = code
            scene.code_attempts = code_attempts
            scene.fix_attempts = fix_attempts
            scene.last_error = None
            scene.final_path = path
            scene.status = SceneStatus.RENDERED
            await uow.commit()

    async def scene_failed(self, index: int, error: str) -> None:
        async with self.uow.write() as uow:
            scene = await uow.videos.scene(self.video_id, index)
            if scene is None:
                return
            scene.status = SceneStatus.FAILED
            scene.last_error = error
            await uow.commit()

    async def scene_file(self, index: int) -> SceneFile:
        async with self.uow.read() as uow:
            scene = await uow.videos.scene(self.video_id, index)
            path = scene.final_path if scene else None
        if path is None:
            raise RuntimeError(f"scene {index} has no final render")
        video = await self.media.read_file(path)
        srt_path = path.removesuffix(".mp4") + ".srt"
        try:
            srt = (await self.media.read_file(srt_path)).decode("utf-8")
        except FileNotFoundError:
            srt = None
        return SceneFile(video=video, srt=srt)

    async def save_video(self, video: bytes, srt: str | None, duration_s: float | None) -> None:
        file_path = await self.media.write_file(self.video_id, VIDEO_FILE, video)
        srt_path = None
        if srt is not None:
            srt_path = await self.media.write_file(self.video_id, SRT_FILE, srt.encode("utf-8"))
        async with self.uow.write() as uow:
            row = await uow.videos.get_for_job(self.video_id)
            if row is None:
                return
            row.file_path = file_path
            row.srt_path = srt_path
            row.duration_s = duration_s
            await uow.commit()

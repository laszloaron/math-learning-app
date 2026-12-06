"""`TopicService` (docs/backend.md §6.6; explanation-pipeline.md; US-02 - US-18, US-38, US-42).

Flows (§6.6):
- **create**: stage 0 first, outside any transaction (B6). `vague`/`not_math` →
  `NeedsClarification` (422), nothing stored; an LLM error propagates (503), nothing stored.
  With `ok`: one write transaction inserts the topic (`generating`) and its job, links the
  prerequisite or the chat concept it came from, and queues a video if one was requested.
- **explanation finished**: explanation, prerequisite rows and `ready` in one transaction; with
  no prerequisites it is unlocked in the same transaction. A failed explanation fails the queued
  video too.
- **unlock** (`_unlock`, the only code that sets `explanation_unlocked`): after the commit,
  publish and start the queued video. Callers: no prerequisites, auto-unlock, the button.
- **delete**: cancel the jobs (and await), one transaction (`link_deleted_at`, delete), then the
  video folders and the events.
"""

from dataclasses import dataclass, field

from app.db.models import ChatSession, Job, Prerequisite, Topic, utcnow
from app.db.uow import UnitOfWork, UnitOfWorkFactory
from app.db.views import PrerequisiteView, TopicSummary
from app.domain import transitions
from app.domain.enums import (
    DetailLevel,
    JobKind,
    JobStatus,
    ModelPanel,
    PrerequisiteState,
    TopicStatus,
)
from app.domain.errors import Invalid, InvalidState, NeedsClarification, NotFound
from app.domain.titles import match_key
from app.events.bus import chat_updated, topic_deleted, topic_updated
from app.jobs.context import JobContext
from app.jobs.runner import JobRunner, mark_failed, requeue
from app.llm.factory import LLMFactory
from app.pipelines.explanation.checks import ExplanationChecker
from app.pipelines.explanation.pipeline import ExplanationPipeline
from app.pipelines.explanation.validate import TopicValidator
from app.pipelines.explanation.write import ExplanationWriter, TopicInput
from app.pipelines.shared.concepts import MAX_EXISTING_TITLES, ConceptExtractor
from app.prompts.library import PromptLibrary
from app.services.media import MediaStore
from app.services.models import ModelService
from app.services.videos import VideoService

MAX_TITLE = 200
NOT_READY = "The explanation is not ready yet."


@dataclass
class VideoRequest:
    prompt: str | None
    model: str


@dataclass
class TopicDetail:
    """`GET /api/topics/{id}` (backend.md §6.7): everything the topic page needs."""

    summary: TopicSummary
    detail_level: str
    user_prompt: str | None
    model: str
    created_from_topic_id: int | None
    explanation_md: str | None
    prerequisites: list[PrerequisiteView]
    lineage: list[tuple[int, str]]
    error: str | None


@dataclass
class OpenResult:
    """`open_prerequisite`: an existing topic to open, or the prefill for a new one (US-14)."""

    topic_id: int | None = None
    title: str | None = None
    from_prerequisite_id: int | None = None


@dataclass
class _AfterCommit:
    unlocked: list[int] = field(default_factory=list)


class TopicService:
    def __init__(
        self,
        *,
        uow: UnitOfWorkFactory,
        runner: JobRunner,
        factory: LLMFactory,
        models: ModelService,
        videos: VideoService,
        media: MediaStore,
        prompts: PromptLibrary,
        checker: ExplanationChecker,
    ) -> None:
        self.uow = uow
        self.runner = runner
        self.factory = factory
        self.models = models
        self.videos = videos
        self.media = media
        self.prompts = prompts
        self.checker = checker
        self.validator = TopicValidator(prompts)
        self.extractor = ConceptExtractor(prompts)

    # --- reads --------------------------------------------------------------------------------

    async def list_topics(self, user_id: int, query: str | None = None) -> list[TopicSummary]:
        async with self.uow.read() as uow:
            return list(await uow.topics.list_summaries(user_id, query))

    async def detail(self, user_id: int, topic_id: int) -> TopicDetail:
        async with self.uow.read() as uow:
            topic = await uow.topics.get(user_id, topic_id)
            summary = await uow.topics.summary(user_id, topic_id)
            if topic is None or summary is None:
                raise NotFound("No such topic.")
            error = None
            if topic.status == TopicStatus.FAILED:
                job = await uow.jobs.for_explanation(topic.id)
                error = job.error_message if job else None
            return TopicDetail(
                summary=summary,
                detail_level=str(topic.detail_level),
                user_prompt=topic.user_prompt,
                model=topic.model,
                created_from_topic_id=topic.created_from_topic_id,
                # Hidden until unlocked (US-13), so a client can't skip the prerequisites.
                explanation_md=topic.explanation_md if topic.explanation_unlocked else None,
                prerequisites=list(await uow.topics.prerequisites(user_id, topic_id)),
                lineage=await uow.topics.lineage(user_id, topic_id),
                error=error,
            )

    async def delete_impact(self, user_id: int, topic_id: int) -> list[tuple[int, str]]:
        async with self.uow.read() as uow:
            if await uow.topics.get(user_id, topic_id) is None:
                raise NotFound("No such topic.")
            links = await uow.topics.incoming_links(user_id, topic_id)
            return [(link.from_topic_id, link.from_topic_title) for link in links]

    async def breadcrumb(self, user_id: int, topic_id: int) -> list[tuple[int, str]]:
        async with self.uow.read() as uow:
            return await uow.topics.lineage(user_id, topic_id)

    # --- create (US-09 - US-12, US-14, US-36, US-11) ------------------------------------------

    async def create(
        self,
        user_id: int,
        *,
        topic_text: str,
        detail_level: DetailLevel,
        user_prompt: str | None,
        model: str,
        from_prerequisite_id: int | None = None,
        from_chat_concept_id: int | None = None,
        video: VideoRequest | None = None,
    ) -> Topic:
        await self.models.check_model(user_id, model)
        if video is not None:
            await self.models.check_model(user_id, video.model)
        # Stage 0, before anything is stored (explanation-pipeline.md §2).
        llm = await self.factory.for_step(user_id, "explanation.validate")
        result = await self.validator.validate(llm, topic_text)
        if result.status != "ok" or not result.title:
            raise NeedsClarification(result.clarifying_question or "", result.suggestions)
        title = result.title[:MAX_TITLE]

        after = _AfterCommit()
        async with self.uow.write() as uow:
            topic = Topic(
                user_id=user_id,
                title=title,
                match_key=match_key(title),
                detail_level=detail_level,
                user_prompt=user_prompt,
                status=TopicStatus.GENERATING,
                explanation_unlocked=False,
                model=model,
                prompt_version=self.prompts.version("explanation"),
            )
            uow.topics.add(topic)
            await uow.flush()
            job = Job(
                kind=JobKind.EXPLANATION,
                topic_id=topic.id,
                status=JobStatus.QUEUED,
                stage_outputs={},
            )
            uow.jobs.add(job)
            uow.publish(topic_updated(user_id, topic.id))
            if from_prerequisite_id is not None:
                await self._link_new(uow, user_id, topic, from_prerequisite_id, after)
            if from_chat_concept_id is not None:
                concept = await uow.chat.concept_for_user(user_id, from_chat_concept_id)
                if concept is not None and concept.started_topic_id is None:
                    concept.started_topic_id = topic.id  # the button becomes non-clickable
                    parent = await self._chat_topic_id(uow, concept.message_id)
                    if parent is not None:
                        uow.publish(chat_updated(user_id, parent))
            if video is not None:
                await self.videos.queue_in(uow, user_id, topic, video.prompt, video.model)
            await uow.commit()
        self.runner.submit(job.id, JobKind.EXPLANATION)
        await self._after(after)
        await self.models.remember(user_id, ModelPanel.EXPLANATION, model)
        if video is not None:
            await self.models.remember(user_id, ModelPanel.VIDEO, video.model)
        return topic

    @staticmethod
    async def _chat_topic_id(uow: UnitOfWork, message_id: int) -> int | None:
        message = await uow.chat.get_for_job(message_id)
        if message is None:
            return None
        session = await uow.session.get(ChatSession, message.session_id)
        return session.topic_id if session else None

    async def _link_new(
        self,
        uow: UnitOfWork,
        user_id: int,
        topic: Topic,
        prerequisite_id: int,
        after: _AfterCommit,
    ) -> None:
        """US-14: the prerequisite becomes a link to the new topic. Only an `open` one: a
        double submit must not move a link."""
        prerequisite = await uow.topics.prerequisite_for_user(user_id, prerequisite_id)
        if prerequisite is None or prerequisite.topic_id == topic.id:
            return
        state = await uow.topics.prerequisite_state(prerequisite.id)
        if state != PrerequisiteState.OPEN:
            return
        prerequisite.linked_topic_id = topic.id
        topic.created_from_topic_id = prerequisite.topic_id
        await uow.flush()
        parent = await uow.topics.get(user_id, prerequisite.topic_id)
        if parent is not None:
            uow.publish(topic_updated(user_id, parent.id))
            await self._maybe_unlock(uow, parent, after)

    # --- unlock (US-16) -----------------------------------------------------------------------

    def _unlock(self, uow: UnitOfWork, topic: Topic, after: _AfterCommit) -> None:
        """The only code that sets `explanation_unlocked`. Unlocking twice does nothing."""
        if topic.explanation_unlocked:
            return
        topic.explanation_unlocked = True
        uow.publish(topic_updated(topic.user_id, topic.id))
        after.unlocked.append(topic.id)

    async def _maybe_unlock(self, uow: UnitOfWork, topic: Topic, after: _AfterCommit) -> None:
        """Auto-unlock: no prerequisite is `open` (assumption 2 in user_stories.md)."""
        if topic.status != TopicStatus.READY or topic.explanation_unlocked:
            return
        await uow.flush()
        if not await uow.topics.has_open_prerequisite(topic.id):
            self._unlock(uow, topic, after)

    async def _after(self, after: _AfterCommit) -> None:
        """After the commit: start the video queued at setup (US-11)."""
        for topic_id in after.unlocked:
            await self.videos.start_queued(topic_id)

    async def unlock(self, user_id: int, topic_id: int) -> None:
        after = _AfterCommit()
        async with self.uow.write() as uow:
            topic = await self._ready_topic(uow, user_id, topic_id)
            self._unlock(uow, topic, after)
            await uow.commit()
        await self._after(after)

    async def _ready_topic(self, uow: UnitOfWork, user_id: int, topic_id: int) -> Topic:
        topic = await uow.topics.get(user_id, topic_id)
        if topic is None:
            raise NotFound("No such topic.")
        if topic.status != TopicStatus.READY:
            raise InvalidState(NOT_READY)
        return topic

    # --- prerequisites (US-14, US-15, US-42) --------------------------------------------------

    async def mark_prerequisite_known(self, user_id: int, topic_id: int, pid: int) -> None:
        after = _AfterCommit()
        async with self.uow.write() as uow:
            topic = await self._ready_topic(uow, user_id, topic_id)
            prerequisite = await uow.topics.prerequisite(user_id, topic_id, pid)
            if prerequisite is None:
                raise NotFound("No such prerequisite.")
            if await uow.topics.prerequisite_state(pid) != PrerequisiteState.OPEN:
                raise InvalidState("Only an open prerequisite can be marked as known.")
            prerequisite.is_known = True
            uow.publish(topic_updated(user_id, topic_id))
            await self._maybe_unlock(uow, topic, after)
            await uow.commit()
        await self._after(after)

    async def open_prerequisite(self, user_id: int, topic_id: int, pid: int) -> OpenResult:
        """US-14: an existing topic with the same `match_key` (the newest, whatever its status)
        opens and the prerequisite links to it; otherwise the prefill for a new topic."""
        after = _AfterCommit()
        async with self.uow.write() as uow:
            topic = await self._ready_topic(uow, user_id, topic_id)
            prerequisite = await uow.topics.prerequisite(user_id, topic_id, pid)
            if prerequisite is None:
                raise NotFound("No such prerequisite.")
            state = await uow.topics.prerequisite_state(pid)
            if state == PrerequisiteState.LINKED:
                return OpenResult(topic_id=prerequisite.linked_topic_id)
            if state != PrerequisiteState.OPEN:
                raise InvalidState("This prerequisite can't be opened.")
            match = await uow.topics.newest_by_match_key(user_id, prerequisite.match_key)
            if match is None or match.id == topic_id:
                return OpenResult(title=prerequisite.title, from_prerequisite_id=pid)
            prerequisite.linked_topic_id = match.id
            uow.publish(topic_updated(user_id, topic_id))
            await self._maybe_unlock(uow, topic, after)
            await uow.commit()
        await self._after(after)
        return OpenResult(topic_id=match.id)

    # --- rename, retry, delete ----------------------------------------------------------------

    async def rename(self, user_id: int, topic_id: int, title: str) -> None:
        title = " ".join(title.split())
        if not title or len(title) > MAX_TITLE:
            raise Invalid(f"The title needs 1 to {MAX_TITLE} characters.")
        async with self.uow.write() as uow:
            topic = await uow.topics.get(user_id, topic_id)
            if topic is None:
                raise NotFound("No such topic.")
            topic.title = title
            topic.match_key = match_key(title)
            uow.publish(topic_updated(user_id, topic_id))
            # Topics that link to it show the new title (v_prerequisite reads it live).
            for link in await uow.topics.incoming_links(user_id, topic_id):
                uow.publish(topic_updated(user_id, link.from_topic_id))
            await uow.commit()

    async def retry(self, user_id: int, topic_id: int) -> None:
        """US-38: resumes from the job's failed stage, with the same model."""
        async with self.uow.write() as uow:
            topic = await uow.topics.get(user_id, topic_id)
            if topic is None:
                raise NotFound("No such topic.")
            transitions.check("topic", topic.status, TopicStatus.GENERATING)
            topic.status = TopicStatus.GENERATING
            job = await uow.jobs.for_explanation(topic.id)
            if job is None:
                job = Job(
                    kind=JobKind.EXPLANATION,
                    topic_id=topic.id,
                    status=JobStatus.QUEUED,
                    stage_outputs={},
                )
                uow.jobs.add(job)
            else:
                transitions.check("job", job.status, JobStatus.QUEUED)
                requeue(job)
            uow.publish(topic_updated(user_id, topic_id))
            await uow.commit()
        self.runner.submit(job.id, JobKind.EXPLANATION)

    async def delete(self, user_id: int, topic_id: int) -> None:
        async with self.uow.read() as uow:
            if await uow.topics.get(user_id, topic_id) is None:
                raise NotFound("No such topic.")
            job_ids = await uow.jobs.active_ids_for_topic(topic_id)
        for job_id in job_ids:
            await self.runner.cancel(job_id)
        now = utcnow()
        async with self.uow.write() as uow:
            topic = await uow.topics.get(user_id, topic_id)
            if topic is None:
                return
            video_ids = await uow.videos.ids_for_topic(topic_id)
            linking: set[int] = set()
            for prerequisite in await uow.topics.links_to(topic_id):
                prerequisite.link_deleted_at = now  # US-42
                linking.add(prerequisite.topic_id)
            await uow.topics.delete(topic)
            uow.publish(topic_deleted(user_id, topic_id))
            for other in linking - {topic_id}:
                uow.publish(topic_updated(user_id, other))
            await uow.commit()
        for video_id in video_ids:
            await self.media.delete_video_dir(video_id)

    # --- the explanation job ------------------------------------------------------------------

    async def run(self, ctx: JobContext) -> None:
        async with self.uow.read() as uow:
            job = await uow.jobs.get(ctx.job_id)
            assert job is not None
            topic = await uow.topics.get_for_job(job.topic_id)
            if topic is None:
                return
            user_id, topic_id = topic.user_id, topic.id
            data = TopicInput(
                title=topic.title,
                detail_level=topic.detail_level,
                user_prompt=topic.user_prompt,
            )
            existing = await uow.topics.recent_titles(user_id, MAX_EXISTING_TITLES, topic_id)
            model = topic.model
        pipeline = ExplanationPipeline(
            writer=ExplanationWriter(self.prompts),
            checker=self.checker,
            extractor=self.extractor,
            writer_llm=await self.factory.for_step(user_id, "explanation.write", model),
            extractor_llm=await self.factory.for_step(user_id, "explanation.extract"),
        )
        result = await pipeline.run(data, existing, ctx)

        after = _AfterCommit()
        async with self.uow.write() as uow:  # one transaction (explanation-pipeline.md §7)
            topic = await uow.topics.get_for_job(topic_id)
            if topic is None:
                return
            transitions.check("topic", topic.status, TopicStatus.READY)
            for old in await uow.topics.prerequisite_rows(topic_id):
                await uow.session.delete(old)  # a resumed run replaces a partial write
            await uow.flush()
            for position, concept in enumerate(result.prerequisites):
                uow.topics.add_prerequisite(
                    Prerequisite(
                        topic_id=topic_id,
                        position=position,
                        title=concept.title,
                        match_key=concept.match_key,
                        reason=concept.reason,
                    )
                )
            topic.explanation_md = result.markdown
            topic.status = TopicStatus.READY
            topic.prompt_version = self.prompts.version("explanation")
            uow.publish(topic_updated(user_id, topic_id))
            if not result.prerequisites:
                self._unlock(uow, topic, after)  # US-13: shown directly
            await uow.commit()
        await self._after(after)

    async def failed(self, job_id: int, kind: str, message: str) -> None:
        async with self.uow.write() as uow:
            job = await uow.jobs.get(job_id)
            if job is None:
                return
            mark_failed(job, message)
            topic = await uow.topics.get_for_job(job.topic_id)
            if topic is not None:
                if topic.status == TopicStatus.GENERATING:
                    topic.status = TopicStatus.FAILED
                await self.videos.fail_queued(uow, topic)
                uow.publish(topic_updated(topic.user_id, topic.id))
            await uow.commit()

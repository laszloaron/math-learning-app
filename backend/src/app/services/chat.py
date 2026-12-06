"""`ChatService` (docs/backend.md §3.5, §6.6 "Chat question", "Retry a failed question";
architecture.md §5 "Conversations"; US-31 - US-37).

- One session per topic, created by the first question (or by *Explain*, US-31).
- A learner message is `pending` while its `chat_answer` job runs. The answer is generated
  **before** the concept check: with no concepts it is `visible` and the question `answered`;
  otherwise the answer is `held` (never returned by the API), a `concept_check` message lists the
  concepts, and the question is `waiting` until *Continue* (US-35/36).
- Only one learner message may be in flight: a new question while the last one is `pending` or
  `waiting` is a 409.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime

from app.db.models import ChatConcept, ChatMessage, ChatSession, Job, Topic
from app.db.uow import UnitOfWork, UnitOfWorkFactory
from app.domain import transitions
from app.domain.enums import ChatKind, ChatRole, ChatStatus, JobKind, JobStatus, ModelPanel
from app.domain.errors import EXPLANATION_FIRST, Conflict, Invalid, InvalidState, NotFound
from app.events.bus import chat_updated
from app.jobs.context import JobContext
from app.jobs.runner import JobRunner, mark_failed, requeue
from app.llm.factory import LLMFactory
from app.pipelines.chat.answer import ChatAnswerer
from app.pipelines.chat.history import ChatHistoryBuilder, ChatInput, Exchange
from app.pipelines.chat.pipeline import ChatAnswerPipeline
from app.pipelines.shared.concepts import MAX_EXISTING_TITLES, ConceptExtractor
from app.prompts.library import PromptLibrary
from app.services.models import ModelService
from app.services.tests import TestService

MAX_QUESTION_CHARS = 4000
BUSY = "Wait for the answer to the last question first."
NO_QUESTION = "No such message."

LEARNER_KINDS = (ChatKind.QUESTION, ChatKind.EXPLAIN_REQUEST)
IN_FLIGHT = (ChatStatus.PENDING, ChatStatus.WAITING)


@dataclass
class ChatConceptView:
    id: int
    title: str
    started_topic_id: int | None


@dataclass
class ChatMessageView:
    id: int
    role: str
    kind: str
    status: str
    text: str  # `display_text` for an Explain request, else the content
    created_at: datetime
    reply_to_id: int | None = None
    error: str | None = None  # a failed learner message: the job's message
    concepts: list[ChatConceptView] = field(default_factory=list)


@dataclass
class ChatView:
    topic_id: int
    messages: list[ChatMessageView]


class ChatService:
    def __init__(
        self,
        *,
        uow: UnitOfWorkFactory,
        runner: JobRunner,
        factory: LLMFactory,
        models: ModelService,
        prompts: PromptLibrary,
        tests: TestService,
        extractor: ConceptExtractor,
    ) -> None:
        self.uow = uow
        self.runner = runner
        self.factory = factory
        self.models = models
        self.prompts = prompts
        self.tests = tests
        self.extractor = extractor
        self.answerer = ChatAnswerer(ChatHistoryBuilder(prompts))

    # --- reading -------------------------------------------------------------------------------

    async def get(self, user_id: int, topic_id: int) -> ChatView:
        async with self.uow.read() as uow:
            await self._topic(uow, user_id, topic_id)
            session = await uow.chat.session_for_topic(topic_id)
            if session is None:
                return ChatView(topic_id=topic_id, messages=[])
            rows = [m for m in await uow.chat.messages(session.id) if m.status != ChatStatus.HELD]
            checks = [m.id for m in rows if m.kind == ChatKind.CONCEPT_CHECK]
            concepts: dict[int, list[ChatConceptView]] = {}
            for c in await uow.chat.concepts(checks):
                concepts.setdefault(c.message_id, []).append(
                    ChatConceptView(id=c.id, title=c.title, started_topic_id=c.started_topic_id)
                )
            views: list[ChatMessageView] = []
            for m in rows:
                error = None
                if m.status == ChatStatus.FAILED:
                    job = await uow.jobs.for_chat_message(m.id)
                    error = job.error_message if job else None
                views.append(
                    ChatMessageView(
                        id=m.id,
                        role=m.role,
                        kind=m.kind,
                        status=m.status,
                        text=m.display_text or m.content,
                        created_at=m.created_at,
                        reply_to_id=m.reply_to_id,
                        error=error,
                        concepts=concepts.get(m.id, []),
                    )
                )
        return ChatView(topic_id=topic_id, messages=views)

    @staticmethod
    async def _topic(uow: UnitOfWork, user_id: int, topic_id: int) -> Topic:
        topic = await uow.topics.get(user_id, topic_id)
        if topic is None:
            raise NotFound("No such topic.")
        return topic

    @staticmethod
    def _check_unlocked(topic: Topic) -> None:
        if not topic.explanation_unlocked:
            raise InvalidState(EXPLANATION_FIRST)

    # --- asking (US-32, US-31) -----------------------------------------------------------------

    async def ask(self, user_id: int, topic_id: int, text: str, model: str) -> ChatView:
        text = text.strip()
        if not text:
            raise Invalid("Write a question first.")
        if len(text) > MAX_QUESTION_CHARS:
            raise Invalid(f"A question can be at most {MAX_QUESTION_CHARS} characters.")
        async with self.uow.read() as uow:
            self._check_unlocked(await self._topic(uow, user_id, topic_id))
        await self.models.check_model(user_id, model)
        await self._insert(
            user_id,
            topic_id,
            ChatMessage(
                role=ChatRole.USER,
                kind=ChatKind.QUESTION,
                status=ChatStatus.PENDING,
                content=text,
                model=model,
            ),
        )
        await self.models.remember(user_id, ModelPanel.CHAT, model)
        return await self.get(user_id, topic_id)

    async def explain_question(self, user_id: int, question_id: int, model: str) -> ChatView:
        """US-31: the T1 message of an evaluated test question, in the topic's chat (the session
        is started if there is none)."""
        message = await self.tests.explain_message(user_id, question_id)
        async with self.uow.read() as uow:
            self._check_unlocked(await self._topic(uow, user_id, message.topic_id))
        await self.models.check_model(user_id, model)
        await self._insert(
            user_id,
            message.topic_id,
            ChatMessage(
                role=ChatRole.USER,
                kind=ChatKind.EXPLAIN_REQUEST,
                status=ChatStatus.PENDING,
                content=message.content,
                display_text=message.display_text,
                test_question_id=question_id,
                model=model,
            ),
        )
        await self.models.remember(user_id, ModelPanel.CHAT, model)
        return await self.get(user_id, message.topic_id)

    async def _insert(self, user_id: int, topic_id: int, message: ChatMessage) -> None:
        """One write transaction: the session if missing, the learner message, its job."""
        async with self.uow.write() as uow:
            topic = await self._topic(uow, user_id, topic_id)
            self._check_unlocked(topic)
            session = await uow.chat.session_for_topic(topic_id)
            if session is None:
                session = ChatSession(topic_id=topic_id)
                uow.chat.add(session)
                await uow.flush()
            else:
                last = await uow.chat.last_learner_message(session.id)
                if last is not None and last.status in IN_FLIGHT:
                    raise Conflict(BUSY)
            message.session_id = session.id
            uow.chat.add(message)
            await uow.flush()
            job = Job(
                kind=JobKind.CHAT_ANSWER,
                topic_id=topic_id,
                chat_message_id=message.id,
                status=JobStatus.QUEUED,
            )
            uow.jobs.add(job)
            uow.publish(chat_updated(user_id, topic_id))
            await uow.commit()
        self.runner.submit(job.id, JobKind.CHAT_ANSWER)

    # --- after the answer (US-35/36) ------------------------------------------------------------

    async def continue_(self, user_id: int, topic_id: int, message_id: int) -> ChatView:
        """*Continue* after a concept check: the held answer becomes visible, no LLM call."""
        async with self.uow.write() as uow:
            message = await self._learner_message(uow, user_id, topic_id, message_id)
            if message.status != ChatStatus.WAITING:
                raise InvalidState("This question is not waiting for you.")
            transitions.check("chat_question", message.status, ChatStatus.ANSWERED)
            message.status = ChatStatus.ANSWERED
            for reply in await uow.chat.replies(message.id):
                if reply.kind == ChatKind.ANSWER and reply.status == ChatStatus.HELD:
                    transitions.check("chat_answer", reply.status, ChatStatus.VISIBLE)
                    reply.status = ChatStatus.VISIBLE
            uow.publish(chat_updated(user_id, topic_id))
            await uow.commit()
        return await self.get(user_id, topic_id)

    async def retry(self, user_id: int, topic_id: int, message_id: int) -> ChatView:
        """Only the session's last learner message, only if `failed` (§6.6). The same job row is
        re-queued (one row per message, §3.7) with the model stored on the message (B12)."""
        async with self.uow.write() as uow:
            self._check_unlocked(await self._topic(uow, user_id, topic_id))
            message = await self._learner_message(uow, user_id, topic_id, message_id)
            last = await uow.chat.last_learner_message(message.session_id)
            if message.status != ChatStatus.FAILED or last is None or last.id != message.id:
                raise InvalidState("Only the last question can be retried, and only if it failed.")
            transitions.check("chat_question", message.status, ChatStatus.PENDING)
            message.status = ChatStatus.PENDING
            job = await uow.jobs.for_chat_message(message.id)
            assert job is not None
            requeue(job)
            uow.publish(chat_updated(user_id, topic_id))
            await uow.commit()
        self.runner.submit(job.id, JobKind.CHAT_ANSWER)
        return await self.get(user_id, topic_id)

    @staticmethod
    async def _learner_message(
        uow: UnitOfWork, user_id: int, topic_id: int, message_id: int
    ) -> ChatMessage:
        message = await uow.chat.message(user_id, topic_id, message_id)
        if message is None or message.kind not in LEARNER_KINDS:
            raise NotFound(NO_QUESTION)
        return message

    async def close(self, user_id: int, topic_id: int) -> None:
        """US-34: cancel a running answer and await it, then delete the session (cascade)."""
        async with self.uow.read() as uow:
            await self._topic(uow, user_id, topic_id)
            session = await uow.chat.session_for_topic(topic_id)
            if session is None:
                return
            ids = [m.id for m in await uow.chat.messages(session.id)]
            active = await uow.jobs.active_ids_for_chat(ids)
        for job_id in active:
            await self.runner.cancel(job_id)
        async with self.uow.write() as uow:
            await self._topic(uow, user_id, topic_id)
            session = await uow.chat.session_for_topic(topic_id)
            if session is not None:
                await uow.chat.delete_session(session)
            uow.publish(chat_updated(user_id, topic_id))
            await uow.commit()

    # --- the job handler -----------------------------------------------------------------------

    async def run(self, ctx: JobContext) -> None:
        async with self.uow.read() as uow:
            job = await uow.jobs.get(ctx.job_id)
            assert job is not None and job.chat_message_id is not None
            message = await uow.chat.get_for_job(job.chat_message_id)
            topic = await uow.topics.get_for_job(job.topic_id)
            if message is None or topic is None:
                return
            rows = await uow.chat.messages(message.session_id)
            data = ChatInput(
                title=topic.title,
                explanation_md=topic.explanation_md or "",
                history=self._history(rows, before=message.id),
                question=message.content,
                existing_titles=await uow.topics.recent_titles(
                    topic.user_id, MAX_EXISTING_TITLES, topic.id
                ),
                exclude_keys=sorted(
                    await uow.chat.skipped_keys(message.session_id)
                    | await uow.topics.match_keys(topic.user_id)
                    | await uow.topics.known_prerequisite_keys(topic.id)
                ),
            )
            user_id, topic_id, message_id = topic.user_id, topic.id, message.id
            session_id, model = message.session_id, message.model
        pipeline = ChatAnswerPipeline(
            answerer=self.answerer,
            extractor=self.extractor,
            answer_llm=await self.factory.for_step(user_id, "chat.answer", model),
            extractor_llm=await self.factory.for_step(user_id, "chat.extract"),
        )
        result = await pipeline.run(data, ctx)

        async with self.uow.write() as uow:
            message = await uow.chat.get_for_job(message_id)
            if message is None or message.status != ChatStatus.PENDING:
                return
            held = bool(result.concepts)
            answer = ChatMessage(
                session_id=session_id,
                role=ChatRole.ASSISTANT,
                kind=ChatKind.ANSWER,
                status=ChatStatus.HELD if held else ChatStatus.VISIBLE,
                content=result.answer,
                reply_to_id=message_id,
                model=model,
                prompt_version=self.prompts.version("chat"),
            )
            uow.chat.add(answer)
            if held:
                check = ChatMessage(
                    session_id=session_id,
                    role=ChatRole.ASSISTANT,
                    kind=ChatKind.CONCEPT_CHECK,
                    status=ChatStatus.SHOWN,
                    content="",
                    reply_to_id=message_id,
                )
                uow.chat.add(check)
                await uow.flush()
                for position, concept in enumerate(result.concepts):
                    uow.chat.add(
                        ChatConcept(
                            message_id=check.id,
                            position=position,
                            title=concept.title,
                            match_key=concept.match_key,
                        )
                    )
            target = ChatStatus.WAITING if held else ChatStatus.ANSWERED
            transitions.check("chat_question", message.status, target)
            message.status = target
            uow.publish(chat_updated(user_id, topic_id))
            await uow.commit()

    @staticmethod
    def _history(rows: Sequence[ChatMessage], before: int) -> list[Exchange]:
        """Answered learner messages with their visible answers, older than `before`. Concept
        checks, held answers and failed questions are never sent back (architecture.md §5)."""
        answers = {
            m.reply_to_id: m.content
            for m in rows
            if m.kind == ChatKind.ANSWER and m.status == ChatStatus.VISIBLE
        }
        return [
            Exchange(question=m.content, answer=answers[m.id])
            for m in rows
            if m.id < before
            and m.kind in LEARNER_KINDS
            and m.status == ChatStatus.ANSWERED
            and m.id in answers
        ]

    async def failed(self, job_id: int, kind: str, message: str) -> None:
        async with self.uow.write() as uow:
            job = await uow.jobs.get(job_id)
            if job is None or job.chat_message_id is None:
                return
            mark_failed(job, message)
            row = await uow.chat.get_for_job(job.chat_message_id)
            topic = await uow.topics.get_for_job(job.topic_id)
            if row is not None and row.status == ChatStatus.PENDING:
                row.status = ChatStatus.FAILED
            if topic is not None:
                uow.publish(chat_updated(topic.user_id, topic.id))
            await uow.commit()

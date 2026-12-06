"""`AppContainer` (docs/backend.md §5, §6.1, §7): builds every long-lived object once, in
dependency order, and wires the job handlers. The API reads it from `app.state.container`; the
admin CLI builds one too (without starting the background loops).
"""

import logging
from dataclasses import dataclass

from cryptography.fernet import Fernet

from app.config import Settings
from app.db.database import Database
from app.db.repositories.llm_calls import LlmCallRepository
from app.db.uow import UnitOfWorkFactory
from app.domain.enums import JobKind
from app.events.bus import EventBus
from app.jobs.runner import JobRunner
from app.llm.catalog import ModelCatalog
from app.llm.factory import LLMFactory
from app.llm.limits import LLMLimits
from app.llm.status import LLMStatusTracker
from app.llm.vault import KeyVault
from app.pipelines.explanation.checks import ExplanationChecker
from app.pipelines.shared.concepts import ConceptExtractor
from app.prompts.library import PromptLibrary
from app.sandbox.client import HttpSandboxClient
from app.services.account import AccountService
from app.services.auth import AuthService
from app.services.chat import ChatService
from app.services.exam_watch import ExamWatcher
from app.services.maintenance import Maintenance
from app.services.media import MediaStore
from app.services.models import ModelService
from app.services.suggestions import SuggestionService
from app.services.tests import EvaluationHandler, GenerationHandler, TestService
from app.services.topics import TopicService
from app.services.videos import VideoService

log = logging.getLogger(__name__)


def _encryption_key(settings: Settings) -> str:
    key = settings.app_encryption_key
    if key is not None and key.get_secret_value():
        return key.get_secret_value()
    # Only reachable in development (production refuses to start without it, §7 step 1).
    # Keys saved with this one are unreadable after a restart: the learner re-enters the key
    # (KeyUnreadable is the documented recovery path).
    log.warning("APP_ENCRYPTION_KEY is not set: using a temporary key for this run")
    return Fernet.generate_key().decode("ascii")


@dataclass
class AppContainer:
    settings: Settings
    db: Database
    bus: EventBus
    uow: UnitOfWorkFactory
    catalog: ModelCatalog
    vault: KeyVault
    tracker: LLMStatusTracker
    factory: LLMFactory
    runner: JobRunner
    prompts: PromptLibrary
    sandbox: HttpSandboxClient
    media: MediaStore
    auth: AuthService
    models: ModelService
    account: AccountService
    videos: VideoService
    topics: TopicService
    tests: TestService
    chat: ChatService
    suggestions: SuggestionService
    exam_watcher: ExamWatcher
    maintenance: Maintenance

    @classmethod
    def build(
        cls,
        settings: Settings,
        *,
        db: Database | None = None,
        factory: LLMFactory | None = None,
        sandbox: HttpSandboxClient | None = None,
    ) -> "AppContainer":
        """`factory` and `sandbox` are replaced only by the tests (`FakeFactory`, `FakeSandbox`):
        no test calls a real model or the real sandbox (backend.md §8)."""
        db = db or Database(settings.database_url)
        bus = EventBus()
        uow = UnitOfWorkFactory(db, bus)
        catalog = ModelCatalog.load(
            settings.models_catalog,
            shim_base_url=settings.claude_shim_base_url,
            enable_dev_shim=settings.enable_dev_shim,
        )
        vault = KeyVault(_encryption_key(settings))
        tracker = LLMStatusTracker(bus)
        factory = factory or LLMFactory(
            db=db,
            catalog=catalog,
            vault=vault,
            limits=LLMLimits(settings.llm_per_learner_concurrency, settings.llm_global_concurrency),
            tracker=tracker,
            call_log=LlmCallRepository(db),
            log_payloads=settings.llm_log_payloads,
        )
        runner = JobRunner(db)
        prompts = PromptLibrary()
        sandbox = sandbox or HttpSandboxClient(settings.sandbox_url)
        media = MediaStore(settings.media_dir)
        auth = AuthService(uow, session_days=settings.session_days)
        models = ModelService(factory=factory, catalog=catalog, tracker=tracker, uow=uow)
        account = AccountService(
            uow=uow,
            factory=factory,
            catalog=catalog,
            vault=vault,
            tracker=tracker,
            models=models,
            runner=runner,
            media=media,
            auth=auth,
        )
        videos = VideoService(
            uow=uow,
            runner=runner,
            media=media,
            models=models,
            factory=factory,
            prompts=prompts,
            sandbox=sandbox,
        )
        topics = TopicService(
            uow=uow,
            runner=runner,
            factory=factory,
            models=models,
            videos=videos,
            media=media,
            prompts=prompts,
            checker=ExplanationChecker(),
        )
        tests = TestService(
            uow=uow,
            runner=runner,
            factory=factory,
            models=models,
            prompts=prompts,
            sandbox=sandbox,
        )
        chat = ChatService(
            uow=uow,
            runner=runner,
            factory=factory,
            models=models,
            prompts=prompts,
            tests=tests,
            extractor=ConceptExtractor(prompts),
        )
        suggestions = SuggestionService(
            uow=uow, factory=factory, prompts=prompts, starter_topics=settings.starter_topics
        )

        # Job handlers per kind (jobs/ stays kind-agnostic, backend.md §6.4).
        runner.register(JobKind.EXPLANATION, topics)
        runner.register(JobKind.VIDEO, videos)
        runner.register(JobKind.TEST_GENERATION, GenerationHandler(tests))
        runner.register(JobKind.TEST_EVALUATION, EvaluationHandler(tests))
        runner.register(JobKind.CHAT_ANSWER, chat)
        tracker.wire(account.check_key, account.persist_key_status)

        return cls(
            settings=settings,
            db=db,
            bus=bus,
            uow=uow,
            catalog=catalog,
            vault=vault,
            tracker=tracker,
            factory=factory,
            runner=runner,
            prompts=prompts,
            sandbox=sandbox,
            media=media,
            auth=auth,
            models=models,
            account=account,
            videos=videos,
            topics=topics,
            tests=tests,
            chat=chat,
            suggestions=suggestions,
            exam_watcher=ExamWatcher(tests),
            maintenance=Maintenance(db, uow, settings.data_dir / "backups"),
        )

    async def load_key_statuses(self) -> None:
        async with self.uow.read() as uow:
            keys = await uow.keys.all()
            self.tracker.load({k.user_id: k.status for k in keys})

    async def close(self) -> None:
        """Shutdown (§7 step 7), after the loops stopped and the jobs were cancelled."""
        await self.tracker.shutdown()
        await self.factory.close()
        await self.sandbox.close()
        await self.db.dispose()

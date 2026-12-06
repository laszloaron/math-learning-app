"""FastAPI app and lifespan (docs/backend.md §5, §7).

Startup (§7): 1. settings, refuse unsafe production settings, media folders; 2. model catalog and
the strict-schema check of every LLM output model; 3. migrations; 4. `AppContainer`;
5. job recovery and the orphan sweep; 6. `ExamWatcher` and `Maintenance`.
Shutdown (§7 step 7): stop the loops, cancel running jobs (recovered as "interrupted" next time),
close the HTTP clients and the engine.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from app.api import errors
from app.api.routers import auth, chat, events, health, me, media, tests, topics
from app.config import Settings, get_settings, refuse_unsafe_production
from app.container import AppContainer
from app.db.migrate import upgrade
from app.llm.schema import check_all
from app.logs import configure_app_logging, install_log_filters


def api_router() -> APIRouter:
    router = APIRouter(prefix="/api", responses=errors.ERROR_RESPONSES)
    for module in (health, auth, me, topics, tests, chat, events):
        router.include_router(module.router)
    return router


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        # 1. settings
        current = settings or get_settings()
        refuse_unsafe_production(current)
        configure_app_logging(show_exception_messages=not current.is_production)
        app.state.settings = current
        current.data_dir.mkdir(parents=True, exist_ok=True)
        # 2. strict-schema check (the catalog is loaded with the container, step 4)
        check_all()
        # 3. migrations
        await upgrade(current.database_url)
        # 4. container
        container = AppContainer.build(current)
        container.media.ensure()
        await container.load_key_statuses()
        app.state.container = container
        # 5. recovery
        await container.runner.recover_on_startup()
        async with container.uow.read() as uow:
            await container.media.sweep_orphans(await uow.videos.all_ids())
        # 6. background loops (expired sessions are also deleted at startup, §3.0)
        await container.maintenance.cleanup()
        await container.exam_watcher.run_once()
        container.exam_watcher.start()
        container.maintenance.start()
        try:
            yield
        finally:
            # 7. shutdown
            await container.exam_watcher.stop()
            await container.maintenance.stop()
            await container.runner.cancel_all()
            await container.close()
            app.state.container = None

    install_log_filters()
    app = FastAPI(title="Math Learning App", version="0.1.0", lifespan=lifespan)
    errors.install(app)
    app.include_router(api_router())
    app.include_router(media.router, responses=errors.ERROR_RESPONSES)
    return app


app = create_app()

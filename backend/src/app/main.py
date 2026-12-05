"""FastAPI app and lifespan (docs/backend.md §5, §7).

Chassis only: the lifespan loads the settings (which refuse unsafe production settings) and the
health endpoint is a stub. The full startup sequence of backend.md §7 is built in
implementation-plan step 4.1.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routers import health
from app.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings or get_settings()
        yield

    app = FastAPI(title="Math Learning App", version="0.1.0", lifespan=lifespan)
    app.include_router(health.router, prefix="/api")
    return app


app = create_app()

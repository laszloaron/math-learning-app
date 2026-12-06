"""Shared fixtures (docs/backend.md §8).

- `db`: a temporary SQLite **file** migrated with Alembic (not `create_all`), so the migrations,
  `CHECK`s and views are what the tests run against.
- `container`: the real `AppContainer` on that database with `FakeFactory` and `FakeSandbox`.
- `client`: an `httpx.AsyncClient` against the app (lifespan skipped: the container is set
  directly, so no migration of the default path and no background loops).
"""

from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import cast

import httpx
import pytest
from cryptography.fernet import Fernet

from app.config import Settings
from app.container import AppContainer
from app.db.database import Database
from app.db.migrate import upgrade_sync
from app.db.models import User
from app.db.uow import UnitOfWorkFactory
from app.events.bus import EventBus
from app.main import create_app
from app.sandbox.client import HttpSandboxClient
from tests.fakes import FakeFactory, FakeSandbox

PASSWORD = "correct horse battery staple"


@pytest.fixture(autouse=True)
def _no_env_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(Settings.model_config, "env_file", None)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        app_env="development",
        app_encryption_key=Fernet.generate_key().decode("ascii"),  # pyright: ignore[reportArgumentType]
        data_dir=tmp_path / "data",
        media_dir=tmp_path / "media",
        sandbox_url="http://127.0.0.1:9",
    )


@pytest.fixture
def db_url(settings: Settings) -> Iterator[str]:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    upgrade_sync(settings.database_url)
    yield settings.database_url


@pytest.fixture
async def db(db_url: str) -> AsyncIterator[Database]:
    database = Database(db_url)
    yield database
    await database.dispose()


@pytest.fixture
def bus() -> EventBus:
    return EventBus()


@pytest.fixture
def uow(db: Database, bus: EventBus) -> UnitOfWorkFactory:
    return UnitOfWorkFactory(db, bus)


@pytest.fixture
def fake_factory() -> FakeFactory:
    return FakeFactory()


@pytest.fixture
def fake_sandbox() -> FakeSandbox:
    return FakeSandbox()


@pytest.fixture
async def container(
    settings: Settings, db: Database, fake_factory: FakeFactory, fake_sandbox: FakeSandbox
) -> AsyncIterator[AppContainer]:
    built = AppContainer.build(
        settings,
        db=db,
        factory=fake_factory.as_factory(),
        sandbox=cast(HttpSandboxClient, fake_sandbox),
    )
    built.media.ensure()
    yield built
    await built.runner.cancel_all()
    await built.tracker.shutdown()


async def make_user(container: AppContainer, name: str = "alice") -> User:
    """A learner created through the real register flow (one invite each)."""
    _, code = await container.auth.create_invite(note=f"for {name}")
    session = await container.auth.register(code, name, PASSWORD)
    return session.user


async def login(client: httpx.AsyncClient, name: str) -> None:
    response = await client.post("/api/auth/login", json={"username": name, "password": PASSWORD})
    assert response.status_code == 200, response.text


@pytest.fixture
async def client(container: AppContainer) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(container.settings)
    app.state.container = container
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http

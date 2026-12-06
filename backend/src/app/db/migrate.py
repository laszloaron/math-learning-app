"""`alembic upgrade head` at startup (docs/backend.md B9) and in the database tests (§8: a temp
SQLite file migrated with Alembic, not `create_all`, so the migrations and views are tested)."""

import asyncio
from pathlib import Path

from alembic import command
from alembic.config import Config

BACKEND_ROOT = Path(__file__).resolve().parents[3]


def _config(database_url: str) -> Config:
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


def upgrade_sync(database_url: str) -> None:
    command.upgrade(_config(database_url), "head")


async def upgrade(database_url: str) -> None:
    # env.py runs its own event loop (asyncio.run), so it must run outside this one.
    await asyncio.to_thread(upgrade_sync, database_url)

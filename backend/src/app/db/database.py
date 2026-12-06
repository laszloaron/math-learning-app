"""Engine, pragmas, sessions (docs/backend.md §2).

- Every connection gets `foreign_keys=ON`, `journal_mode=WAL`, `busy_timeout=5000`,
  `synchronous=NORMAL`.
- pysqlite/aiosqlite's own transaction handling is turned off and SQLAlchemy emits `BEGIN`
  itself (the documented SQLAlchemy recipe), so a write session can start with
  `BEGIN IMMEDIATE`: it takes the write lock first, so a read-then-write can't fail with
  SQLITE_BUSY at the lock upgrade.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

IMMEDIATE = "sqlite_begin_immediate"


def _on_connect(dbapi_connection: Any, _record: Any) -> None:
    dbapi_connection.isolation_level = None  # SQLAlchemy emits BEGIN itself (below)
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()


def _on_begin(conn: Connection) -> None:
    options = conn.get_execution_options()
    if options.get("isolation_level") == "AUTOCOMMIT":
        return  # e.g. the backup's VACUUM INTO, which can't run inside a transaction
    immediate = options.get(IMMEDIATE, False)
    conn.exec_driver_sql("BEGIN IMMEDIATE" if immediate else "BEGIN")


class Database:
    def __init__(self, url: str) -> None:
        self.engine: AsyncEngine = create_async_engine(url)
        event.listen(self.engine.sync_engine, "connect", _on_connect)
        event.listen(self.engine.sync_engine, "begin", _on_begin)
        self._read = async_sessionmaker(self.engine, expire_on_commit=False)
        self._write = async_sessionmaker(
            self.engine.execution_options(**{IMMEDIATE: True}), expire_on_commit=False
        )

    @classmethod
    def for_file(cls, path: Path) -> "Database":
        return cls(f"sqlite+aiosqlite:///{path.as_posix()}")

    def session(self) -> AsyncSession:
        """A read session (deferred BEGIN)."""
        return self._read()

    def write_session(self) -> AsyncSession:
        """A write session: its transaction starts with BEGIN IMMEDIATE."""
        return self._write()

    @asynccontextmanager
    async def reading(self) -> AsyncIterator[AsyncSession]:
        async with self.session() as session:
            yield session

    async def dispose(self) -> None:
        await self.engine.dispose()

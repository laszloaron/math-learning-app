"""UnitOfWork (docs/backend.md §6.3): one session, the repositories over it, and the events to
send **after** the commit succeeds (never before: the client would refetch the old state; never
on a failed commit: it would be told about a change that never happened)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import Database
from app.db.repositories.chat import ChatRepository
from app.db.repositories.invites import InviteRepository
from app.db.repositories.jobs import JobRepository
from app.db.repositories.keys import KeyRepository
from app.db.repositories.tests import TestRepository
from app.db.repositories.topics import TopicRepository
from app.db.repositories.users import SessionRepository, UserRepository
from app.db.repositories.videos import VideoRepository
from app.events.bus import Event, EventBus


class UnitOfWork:
    def __init__(self, session: AsyncSession, bus: EventBus) -> None:
        self.session = session
        self._bus = bus
        self._events: list[Event] = []
        self.users = UserRepository(session)
        self.sessions = SessionRepository(session)
        self.invites = InviteRepository(session)
        self.keys = KeyRepository(session)
        self.topics = TopicRepository(session)
        self.videos = VideoRepository(session)
        self.tests = TestRepository(session)
        self.chat = ChatRepository(session)
        self.jobs = JobRepository(session)

    def publish(self, event: Event) -> None:
        """Queue an event; it is sent after `commit()` succeeds."""
        self._events.append(event)

    async def flush(self) -> None:
        await self.session.flush()

    async def commit(self) -> None:
        await self.session.commit()
        events, self._events = self._events, []
        for event in events:
            self._bus.publish(event)


class UnitOfWorkFactory:
    def __init__(self, db: Database, bus: EventBus) -> None:
        self.db = db
        self.bus = bus

    @asynccontextmanager
    async def write(self) -> AsyncIterator[UnitOfWork]:
        """A write transaction (BEGIN IMMEDIATE). Rolled back unless `commit()` was called."""
        async with self.db.write_session() as session:
            uow = UnitOfWork(session, self.bus)
            try:
                yield uow
            finally:
                if session.in_transaction():
                    await session.rollback()

    @asynccontextmanager
    async def read(self) -> AsyncIterator[UnitOfWork]:
        async with self.db.session() as session:
            yield UnitOfWork(session, self.bus)

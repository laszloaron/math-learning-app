"""`JobContext` (docs/backend.md §6.4): how pipelines save stage outputs without touching the
database (B7).

`await ctx.stage(name, Schema, produce)`: if the job already has a saved output for `name`,
return it (this is how *Retry* resumes, US-24, US-38); otherwise run `produce()`, validate it,
save it to `jobs.stage_outputs` in its own short transaction (B6) and return it.
"""

from collections.abc import Awaitable, Callable
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel
from sqlalchemy import select

from app.db.database import Database
from app.db.models import Job

T = TypeVar("T", bound=BaseModel)


class StageStore(Protocol):
    async def load(self, job_id: int) -> dict[str, Any]: ...

    async def set_stage(self, job_id: int, name: str) -> None: ...

    async def save(self, job_id: int, name: str, output: Any) -> None: ...

    async def drop(self, job_id: int, names: list[str]) -> None: ...


class JobContext:
    def __init__(self, job_id: int, store: StageStore, outputs: dict[str, Any]) -> None:
        self.job_id = job_id
        self._store = store
        self._outputs = dict(outputs)

    def saved(self, name: str, schema: type[T]) -> T | None:
        raw = self._outputs.get(name)
        return None if raw is None else schema.model_validate(raw)

    async def stage(self, name: str, schema: type[T], produce: Callable[[], Awaitable[T]]) -> T:
        existing = self.saved(name, schema)
        if existing is not None:
            return existing
        await self._store.set_stage(self.job_id, name)
        result = schema.model_validate(await produce())
        dumped = result.model_dump(mode="json")
        await self._store.save(self.job_id, name, dumped)
        self._outputs[name] = dumped
        return result

    async def mark(self, name: str) -> None:
        """Record the current stage without an output (e.g. "video.render")."""
        await self._store.set_stage(self.job_id, name)

    async def forget(self, *names: str) -> None:
        """Drop saved outputs so the next run redoes those stages."""
        for name in names:
            self._outputs.pop(name, None)
        await self._store.drop(self.job_id, list(names))


class DbStageStore:
    """Each write is its own short transaction (B6)."""

    def __init__(self, db: Database) -> None:
        self.db = db

    async def load(self, job_id: int) -> dict[str, Any]:
        async with self.db.session() as session:
            outputs = await session.scalar(select(Job.stage_outputs).where(Job.id == job_id))
            return dict(outputs or {})

    async def set_stage(self, job_id: int, name: str) -> None:
        async with self.db.write_session() as session, session.begin():
            job = await session.get(Job, job_id)
            if job is not None:
                job.stage = name

    async def save(self, job_id: int, name: str, output: Any) -> None:
        async with self.db.write_session() as session, session.begin():
            job = await session.get(Job, job_id)
            if job is not None:
                job.stage_outputs = {**(job.stage_outputs or {}), name: output}
                job.stage = name

    async def drop(self, job_id: int, names: list[str]) -> None:
        async with self.db.write_session() as session, session.begin():
            job = await session.get(Job, job_id)
            if job is not None:
                outputs = dict(job.stage_outputs or {})
                for name in names:
                    outputs.pop(name, None)
                job.stage_outputs = outputs


class MemoryStageStore:
    """A dict-backed store for pipeline tests (backend.md §8)."""

    def __init__(self) -> None:
        self.outputs: dict[int, dict[str, Any]] = {}
        self.stages: dict[int, list[str]] = {}

    async def load(self, job_id: int) -> dict[str, Any]:
        return dict(self.outputs.get(job_id, {}))

    async def set_stage(self, job_id: int, name: str) -> None:
        self.stages.setdefault(job_id, []).append(name)

    async def save(self, job_id: int, name: str, output: Any) -> None:
        self.outputs.setdefault(job_id, {})[name] = output

    async def drop(self, job_id: int, names: list[str]) -> None:
        for name in names:
            self.outputs.get(job_id, {}).pop(name, None)

"""`JobRunner` and `JobContext` (backend.md §6.4, §3.7): resume from a saved stage, cancel and
await, startup recovery, failure mapping."""

import asyncio

from pydantic import BaseModel

from app.db.database import Database
from app.db.models import Job, Topic, User
from app.db.uow import UnitOfWorkFactory
from app.domain.enums import DetailLevel, JobKind, JobStatus, TopicStatus
from app.domain.errors import JobFailed
from app.jobs.context import JobContext, MemoryStageStore
from app.jobs.runner import INTERRUPTED, UNEXPECTED, JobRunner, mark_failed


class Out(BaseModel):
    value: int


class Handler:
    """Runs two stages; `fail_at` makes the second one fail once."""

    def __init__(self, uow: UnitOfWorkFactory) -> None:
        self.uow = uow
        self.calls: list[str] = []
        self.failures: list[str] = []
        self.fail_second = False
        self.block: asyncio.Event | None = None
        self.raise_error: Exception | None = None

    async def run(self, ctx: JobContext) -> None:
        async def first() -> Out:
            self.calls.append("first")
            return Out(value=1)

        async def second() -> Out:
            self.calls.append("second")
            if self.block is not None:
                await self.block.wait()
            if self.raise_error is not None:
                raise self.raise_error
            if self.fail_second:
                self.fail_second = False
                raise JobFailed("checks_failed", "The checks failed.")
            return Out(value=2)

        await ctx.stage("a", Out, first)
        await ctx.stage("b", Out, second)

    async def failed(self, job_id: int, kind: str, message: str) -> None:
        self.failures.append(message)
        async with self.uow.write() as uow:
            job = await uow.jobs.get(job_id)
            assert job is not None
            mark_failed(job, message)
            await uow.commit()


async def _job(uow: UnitOfWorkFactory, status: JobStatus = JobStatus.QUEUED) -> int:
    async with uow.write() as w:
        user = User(username="u", username_key="u", password_hash="x")
        w.users.add(user)
        await w.flush()
        topic = Topic(
            user_id=user.id,
            title="T",
            match_key="t",
            detail_level=DetailLevel.REFRESH,
            status=TopicStatus.GENERATING,
            model="m",
        )
        w.topics.add(topic)
        await w.flush()
        job = Job(kind=JobKind.EXPLANATION, topic_id=topic.id, status=status)
        w.jobs.add(job)
        await w.commit()
        return job.id


async def _settle(runner: JobRunner, job_id: int) -> None:
    for _ in range(500):
        if not runner.is_active(job_id):
            return
        await asyncio.sleep(0.01)
    raise AssertionError("the job did not finish")


async def _status(uow: UnitOfWorkFactory, job_id: int) -> Job:
    async with uow.read() as r:
        job = await r.jobs.get(job_id)
        assert job is not None
        return job


async def test_success_clears_the_stage_outputs(db: Database, uow: UnitOfWorkFactory) -> None:
    runner = JobRunner(db)
    handler = Handler(uow)
    runner.register(JobKind.EXPLANATION, handler)
    job_id = await _job(uow)
    runner.submit(job_id, JobKind.EXPLANATION)
    await _settle(runner, job_id)
    job = await _status(uow, job_id)
    assert job.status == JobStatus.SUCCEEDED
    assert job.stage_outputs == {}
    assert handler.calls == ["first", "second"]


async def test_retry_resumes_from_the_failed_stage(db: Database, uow: UnitOfWorkFactory) -> None:
    runner = JobRunner(db)
    handler = Handler(uow)
    handler.fail_second = True
    runner.register(JobKind.EXPLANATION, handler)
    job_id = await _job(uow)
    runner.submit(job_id, JobKind.EXPLANATION)
    await _settle(runner, job_id)
    job = await _status(uow, job_id)
    assert job.status == JobStatus.FAILED
    assert job.error_message == "The checks failed."
    assert "a" in job.stage_outputs

    async with uow.write() as w:
        row = await w.jobs.get(job_id)
        assert row is not None
        row.status = JobStatus.QUEUED
        row.attempt += 1
        await w.commit()
    runner.submit(job_id, JobKind.EXPLANATION)
    await _settle(runner, job_id)
    assert (await _status(uow, job_id)).status == JobStatus.SUCCEEDED
    # The first stage ran once: the retry reused its saved output.
    assert handler.calls == ["first", "second", "second"]


async def test_cancel_awaits_the_task(db: Database, uow: UnitOfWorkFactory) -> None:
    runner = JobRunner(db)
    handler = Handler(uow)
    handler.block = asyncio.Event()
    runner.register(JobKind.EXPLANATION, handler)
    job_id = await _job(uow)
    runner.submit(job_id, JobKind.EXPLANATION)
    for _ in range(200):
        if "second" in handler.calls:
            break
        await asyncio.sleep(0.01)
    await runner.cancel(job_id)
    assert not runner.is_active(job_id)
    assert (await _status(uow, job_id)).status == JobStatus.CANCELLED


async def test_unexpected_error_gives_the_generic_message(
    db: Database, uow: UnitOfWorkFactory
) -> None:
    runner = JobRunner(db)
    handler = Handler(uow)
    handler.raise_error = RuntimeError("secret internal detail")
    runner.register(JobKind.EXPLANATION, handler)
    job_id = await _job(uow)
    runner.submit(job_id, JobKind.EXPLANATION)
    await _settle(runner, job_id)
    assert handler.failures == [UNEXPECTED]


async def test_recovery_fails_running_and_restarts_queued(
    db: Database, uow: UnitOfWorkFactory
) -> None:
    running = await _job(uow, JobStatus.RUNNING)
    runner = JobRunner(db)
    handler = Handler(uow)
    runner.register(JobKind.EXPLANATION, handler)
    await runner.recover_on_startup()
    assert handler.failures == [INTERRUPTED]
    assert (await _status(uow, running)).status == JobStatus.FAILED


async def test_memory_stage_store_round_trip() -> None:
    store = MemoryStageStore()
    ctx = JobContext(1, store, await store.load(1))
    calls = 0

    async def produce() -> Out:
        nonlocal calls
        calls += 1
        return Out(value=7)

    assert (await ctx.stage("x", Out, produce)).value == 7
    again = JobContext(1, store, await store.load(1))
    assert (await again.stage("x", Out, produce)).value == 7
    assert calls == 1


async def test_shutdown_leaves_running_jobs_for_recovery(
    db: Database, uow: UnitOfWorkFactory
) -> None:
    # Joint run, item 5: a restart marked the running video job `cancelled`, so recovery never
    # saw it and the video stayed `generating` forever (and blocked every new video).
    runner = JobRunner(db)
    handler = Handler(uow)
    handler.block = asyncio.Event()
    runner.register(JobKind.EXPLANATION, handler)
    job_id = await _job(uow)
    runner.submit(job_id, JobKind.EXPLANATION)
    for _ in range(200):
        if "second" in handler.calls:
            break
        await asyncio.sleep(0.01)
    await runner.cancel_all()
    assert not runner.is_active(job_id)
    assert (await _status(uow, job_id)).status == JobStatus.RUNNING

    restarted = JobRunner(db)
    restarted.register(JobKind.EXPLANATION, handler)
    await restarted.recover_on_startup()
    assert handler.failures == [INTERRUPTED]
    assert (await _status(uow, job_id)).status == JobStatus.FAILED

"""`JobRunner` (docs/backend.md §6.4, architecture.md §5 "Jobs").

- Owns the asyncio tasks. `submit` sets the job `running`, runs the kind's handler under that
  kind's semaphore and, on an exception, lets the handler write `failed` (job and resource in
  one transaction). It never interprets a result.
- **`jobs/` knows nothing about job kinds** (backend.md §6.1): each service registers a
  `JobHandler` for its kinds at wiring time. The runner only calls it back.
- `cancel(job_id)` cancels the task **and awaits it**, so the caller deletes rows only after the
  task has stopped writing.
- `recover_on_startup()`: `running` → `failed` ("interrupted", the resource follows through the
  handler); `queued` jobs never started, so they are submitted again.
"""

import asyncio
import contextlib
import logging
import time
from collections.abc import Mapping
from typing import Protocol

from sqlalchemy import select, update

from app.db.database import Database
from app.db.models import Job, utcnow
from app.domain.enums import JobKind, JobStatus
from app.domain.errors import DomainError, JobFailed
from app.jobs.context import DbStageStore, JobContext, StageStore
from app.llm.context import current_job_id
from app.llm.errors import LLMError

log = logging.getLogger(__name__)

INTERRUPTED = "The work was interrupted by a server restart. Try again."
UNEXPECTED = "Something went wrong. Try again."

# Global limits per job kind (architecture.md §5 "Jobs": they protect the server). First
# guesses; tune on the real VPS (§12). Videos are also limited to one per learner (§3.3).
DEFAULT_LIMITS: dict[JobKind, int] = {
    JobKind.EXPLANATION: 8,
    JobKind.VIDEO: 2,
    JobKind.TEST_GENERATION: 4,
    JobKind.TEST_EVALUATION: 4,
    JobKind.CHAT_ANSWER: 8,
}


class JobHandler(Protocol):
    """Implemented by the service that owns a job kind."""

    async def run(self, ctx: JobContext) -> None:
        """Load the inputs, run the pipeline, store the result (and set the job
        `succeeded`) in one transaction."""
        ...

    async def failed(self, job_id: int, kind: str, message: str) -> None:
        """Set the job and its resource `failed` in one transaction, publish the event."""
        ...


class JobRunner:
    def __init__(
        self,
        db: Database,
        *,
        limits: Mapping[JobKind, int] | None = None,
        store: StageStore | None = None,
    ) -> None:
        self.db = db
        self.store = store or DbStageStore(db)
        self._handlers: dict[JobKind, JobHandler] = {}
        self._limits = {
            kind: asyncio.Semaphore(n) for kind, n in {**DEFAULT_LIMITS, **(limits or {})}.items()
        }
        self._tasks: dict[int, asyncio.Task[None]] = {}
        self._shutting_down = False

    def register(self, kind: JobKind, handler: JobHandler) -> None:
        self._handlers[kind] = handler

    @property
    def active_count(self) -> int:
        """Jobs running or waiting for their kind's slot in this process."""
        return len(self._tasks)

    def is_active(self, job_id: int) -> bool:
        task = self._tasks.get(job_id)
        return task is not None and not task.done()

    def submit(self, job_id: int, kind: JobKind | str) -> None:
        """Start the job in the background. Call it after the commit that created or re-queued
        the job row."""
        if self.is_active(job_id):
            return
        task = asyncio.create_task(self._run(job_id, JobKind(kind)), name=f"job-{job_id}")
        self._tasks[job_id] = task
        task.add_done_callback(lambda _t, jid=job_id: self._tasks.pop(jid, None))

    async def cancel(self, job_id: int) -> None:
        task = self._tasks.get(job_id)
        if task is None:
            return
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await task

    async def cancel_all(self) -> None:
        """Shutdown (backend.md §7 step 7): the tasks stop, but their rows stay `running` /
        `queued`, so the next start recovers them (running → "interrupted", queued → run).
        Marking them `cancelled` (as a learner's *Cancel* does) left their resource stuck in
        `generating` with no job, forever (joint run, item 5)."""
        self._shutting_down = True
        for job_id in list(self._tasks):
            await self.cancel(job_id)

    async def recover_on_startup(self) -> None:
        async with self.db.session() as session:
            rows = (
                await session.execute(
                    select(Job.id, Job.kind, Job.status).where(
                        Job.status.in_([JobStatus.RUNNING, JobStatus.QUEUED])
                    )
                )
            ).all()
        for job_id, kind, status in rows:
            handler = self._handlers.get(JobKind(kind))
            if handler is None:
                log.error("no handler for job kind %s (job %s)", kind, job_id)
                continue
            if status == JobStatus.RUNNING:
                log.info("job %s (%s) was interrupted by a restart", job_id, kind)
                await handler.failed(job_id, kind, INTERRUPTED)
            else:
                log.info("job %s (%s) re-queued after a restart", job_id, kind)
                self.submit(job_id, kind)

    async def _run(self, job_id: int, kind: JobKind) -> None:
        handler = self._handlers[kind]
        token = current_job_id.set(job_id)
        started = time.monotonic()

        def took() -> str:
            return f"{time.monotonic() - started:.1f} s"

        # Log lines carry ids and error kinds only: a message can quote learner content.
        try:
            async with self._limits[kind]:
                if not await self._start(job_id):
                    return
                log.info("job %s (%s) started", job_id, kind)
                ctx = JobContext(job_id, self.store, await self.store.load(job_id))
                await handler.run(ctx)
                await self._finish(job_id)
                log.info("job %s (%s) succeeded in %s", job_id, kind, took())
        except asyncio.CancelledError:
            if self._shutting_down:
                log.info("job %s (%s) stopped by shutdown after %s", job_id, kind, took())
            else:
                log.info("job %s (%s) cancelled after %s", job_id, kind, took())
                await asyncio.shield(self._cancelled(job_id))
            raise
        except (JobFailed, LLMError, DomainError) as exc:
            log.warning("job %s (%s) failed after %s: %s", job_id, kind, took(), exc.kind)
            await handler.failed(job_id, kind, exc.message)
        except Exception:
            log.exception("job %s (%s) failed after %s: unexpected error", job_id, kind, took())
            await handler.failed(job_id, kind, UNEXPECTED)
        finally:
            current_job_id.reset(token)

    async def _start(self, job_id: int) -> bool:
        """queued → running. False if the row is gone or no longer queued."""
        async with self.db.write_session() as session, session.begin():
            result = await session.execute(
                update(Job)
                .where(Job.id == job_id, Job.status == JobStatus.QUEUED)
                .values(status=JobStatus.RUNNING, started_at=utcnow(), finished_at=None)
            )
            return result.rowcount > 0  # type: ignore[attr-defined]

    async def _finish(self, job_id: int) -> None:
        """running → succeeded; stage outputs are only needed for resume (backend.md §3.7)."""
        async with self.db.write_session() as session, session.begin():
            await session.execute(
                update(Job)
                .where(Job.id == job_id, Job.status == JobStatus.RUNNING)
                .values(
                    status=JobStatus.SUCCEEDED,
                    stage_outputs={},
                    error_kind=None,
                    error_message=None,
                    finished_at=utcnow(),
                )
            )

    async def _cancelled(self, job_id: int) -> None:
        """The row may already be gone (topic deleted); then nothing is written."""
        try:
            async with self.db.write_session() as session, session.begin():
                await session.execute(
                    update(Job)
                    .where(Job.id == job_id, Job.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]))
                    .values(status=JobStatus.CANCELLED, finished_at=utcnow())
                )
        except Exception:
            log.exception("could not mark job %s cancelled", job_id)


def mark_failed(job: Job, message: str, kind: str = "failed") -> None:
    """Helper for handlers: set a job row `failed` inside the caller's transaction."""
    job.status = JobStatus.FAILED
    job.error_kind = kind
    job.error_message = message
    job.finished_at = utcnow()


def requeue(job: Job) -> None:
    """*Retry*: the same row goes back to `queued` with `attempt + 1`; its stage outputs stay,
    so the run resumes from the failed stage (backend.md §3.7)."""
    job.status = JobStatus.QUEUED
    job.attempt += 1
    job.error_kind = None
    job.error_message = None
    job.finished_at = None

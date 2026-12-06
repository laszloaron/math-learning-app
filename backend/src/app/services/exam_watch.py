"""`ExamWatcher` (docs/backend.md §6.6 "Closing the page", §7 step 6).

The heartbeat fallback of closing an exam: every 15 s, every exam that is `in_progress` with no
heartbeat for 60 s is evaluated. One pass runs immediately at startup, so exams left
`in_progress` while the backend was down are evaluated too.
"""

import asyncio
import contextlib
import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from app.db.models import utcnow
from app.services.tests import TestService

log = logging.getLogger(__name__)

INTERVAL_S = 15.0
NO_HEARTBEAT = timedelta(seconds=60)


class ExamWatcher:
    def __init__(
        self,
        tests: TestService,
        *,
        interval_s: float = INTERVAL_S,
        now: Callable[[], datetime] = utcnow,
    ) -> None:
        self.tests = tests
        self.interval_s = interval_s
        self.now = now
        self._task: asyncio.Task[None] | None = None

    async def run_once(self) -> int:
        return await self.tests.evaluate_abandoned(self.now() - NO_HEARTBEAT)

    def start(self) -> None:
        self._task = asyncio.create_task(self._loop(), name="exam-watcher")

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._task
        self._task = None

    async def _loop(self) -> None:
        while True:
            try:
                count = await self.run_once()
                if count:
                    log.info("evaluated %d abandoned exam(s)", count)
            except asyncio.CancelledError:
                raise
            except Exception:  # one bad pass must not stop the watcher
                log.exception("exam watcher pass failed")
            await asyncio.sleep(self.interval_s)

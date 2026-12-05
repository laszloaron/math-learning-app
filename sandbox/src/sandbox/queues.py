"""Separate, low concurrency limits per kind of work (docs/sandbox.md X8).

A request waits for a slot at most `max_wait_s`; then the endpoint answers 503 with Retry-After,
which the backend's SandboxClient retries (sandbox.md §10).
"""

import asyncio
import contextlib
import os
from collections.abc import AsyncGenerator
from dataclasses import dataclass


class QueueBusy(Exception):
    def __init__(self, kind: str, retry_after_s: int) -> None:
        super().__init__(f"the {kind} queue is full; try again later")
        self.kind = kind
        self.retry_after_s = retry_after_s


@dataclass
class KindQueue:
    kind: str
    limit: int
    max_wait_s: float
    running: int = 0
    waiting: int = 0

    def __post_init__(self) -> None:
        self._semaphore = asyncio.Semaphore(self.limit)

    @contextlib.asynccontextmanager
    async def slot(self) -> AsyncGenerator[None]:
        self.waiting += 1
        try:
            await asyncio.wait_for(self._semaphore.acquire(), timeout=self.max_wait_s)
        except TimeoutError:
            raise QueueBusy(self.kind, retry_after_s=max(5, int(self.max_wait_s / 4))) from None
        finally:
            self.waiting -= 1
        self.running += 1
        try:
            yield
        finally:
            self.running -= 1
            self._semaphore.release()

    def status(self) -> dict[str, int]:
        return {"running": self.running, "waiting": self.waiting}


def _env_int(name: str, default: int) -> int:
    try:
        return max(1, int(os.environ.get(name, default)))
    except ValueError:
        return default


def make_queues() -> dict[str, KindQueue]:
    """X8: renders 1 (RENDER_CONCURRENCY, 2 on a 4-vCPU VPS), Python runs 4, LaTeX checks 2.
    Assembly (ffmpeg stream copy, light) has its own queue so it never waits behind a render."""
    return {
        "render": KindQueue("render", _env_int("RENDER_CONCURRENCY", 1), max_wait_s=600),
        "python": KindQueue("python", 4, max_wait_s=30),
        "latex": KindQueue("latex", 2, max_wait_s=60),
        "assemble": KindQueue("assemble", 1, max_wait_s=120),
    }

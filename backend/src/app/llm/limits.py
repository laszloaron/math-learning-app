"""Concurrency limits (docs/architecture.md §5): per learner (each key has its own rate limit,
so one global limit would make learners wait for each other) and a global cap that protects
the server."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


class LLMLimits:
    def __init__(self, per_learner: int, global_limit: int) -> None:
        self._per_learner = per_learner
        self._global = asyncio.Semaphore(global_limit)
        self._learners: dict[int, asyncio.Semaphore] = {}

    @asynccontextmanager
    async def acquire(self, user_id: int) -> AsyncIterator[None]:
        learner = self._learners.setdefault(user_id, asyncio.Semaphore(self._per_learner))
        async with learner, self._global:
            yield

"""`LLMStatusTracker` (docs/architecture.md §5 "LLM status", backend.md §6.2).

- One status per learner, in memory, started from `user_api_keys.status` after a restart.
- Every change is sent as an `llm.status` event to that learner only. `key_invalid` and
  `quota_exceeded` are also written back to `user_api_keys.status`.
- `rate_limited` and `provider_unreachable` are short-lived: while the learner has an open SSE
  connection, the key is re-checked (`GET /v1/models`) with backoff 30 s, 1, 2, 5 min, then every
  5 min, and the result is reported.
- A *check* never clears `quota_exceeded` (listing models works without credit). Only a real
  call, *Check again* (source `manual`) or a newly saved key does.
"""

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from typing import Literal

from app.domain.enums import KeyStatus, LLMStatus
from app.events.bus import EventBus, llm_status

log = logging.getLogger(__name__)

Source = Literal["call", "check", "manual", "key_saved"]
RECHECK_DELAYS_S = (30.0, 60.0, 120.0, 300.0)
RECHECK_EVERY_S = 300.0
SHORT_LIVED = {LLMStatus.RATE_LIMITED, LLMStatus.PROVIDER_UNREACHABLE}

Checker = Callable[[int], Awaitable[LLMStatus]]
Persister = Callable[[int, KeyStatus], Awaitable[None]]
Sleep = Callable[[float], Awaitable[None]]

_TO_KEY_STATUS = {
    LLMStatus.KEY_INVALID: KeyStatus.INVALID,
    LLMStatus.QUOTA_EXCEEDED: KeyStatus.QUOTA_EXCEEDED,
    LLMStatus.CONNECTED: KeyStatus.VALID,
}

STATUS_FROM_KEY = {
    KeyStatus.VALID: LLMStatus.CONNECTED,
    KeyStatus.INVALID: LLMStatus.KEY_INVALID,
    KeyStatus.QUOTA_EXCEEDED: LLMStatus.QUOTA_EXCEEDED,
}


class LLMStatusTracker:
    def __init__(self, bus: EventBus, *, sleep: Sleep = asyncio.sleep) -> None:
        self._bus = bus
        self._sleep = sleep
        self._status: dict[int, LLMStatus] = {}
        self._persisted: dict[int, KeyStatus] = {}
        self._rechecks: dict[int, asyncio.Task[None]] = {}
        self._checker: Checker | None = None
        self._persist: Persister | None = None
        bus.on_connections_changed(self._connections_changed)

    def wire(self, checker: Checker, persist: Persister) -> None:
        """Set after construction: the checker needs the factory and the key store."""
        self._checker = checker
        self._persist = persist

    def load(self, keys: dict[int, KeyStatus]) -> None:
        """Startup: learners with a saved key start from its stored status; others `no_key`."""
        for user_id, key_status in keys.items():
            self._status[user_id] = STATUS_FROM_KEY[key_status]
            self._persisted[user_id] = key_status

    def get(self, user_id: int) -> LLMStatus:
        return self._status.get(user_id, LLMStatus.NO_KEY)

    def is_connected(self, user_id: int) -> bool:
        return self.get(user_id) == LLMStatus.CONNECTED

    async def report(self, user_id: int, status: LLMStatus, source: Source = "call") -> None:
        current = self.get(user_id)
        if (
            source == "check"
            and current == LLMStatus.QUOTA_EXCEEDED
            and status == LLMStatus.CONNECTED
        ):
            return  # a check can't see credit (architecture.md §5)
        if (
            current == LLMStatus.NO_KEY
            and source in ("call", "check")
            and status != LLMStatus.NO_KEY
        ):
            # A call or check finishing after the key was deleted must not bring it back.
            return
        await self._persist_key_status(user_id, status)
        if status == current:
            return
        self._status[user_id] = status
        self._bus.publish(llm_status(user_id, status.value))
        if status in SHORT_LIVED:
            self._start_recheck(user_id)
        else:
            self._stop_recheck(user_id)

    def forget(self, user_id: int) -> None:
        """The key was deleted (or the account): back to `no_key`."""
        self._stop_recheck(user_id)
        self._persisted.pop(user_id, None)
        if self._status.get(user_id, LLMStatus.NO_KEY) != LLMStatus.NO_KEY:
            self._status[user_id] = LLMStatus.NO_KEY
            self._bus.publish(llm_status(user_id, LLMStatus.NO_KEY.value))

    def set_key_saved(self, user_id: int) -> None:
        """A newly saved and verified key: `connected` (also clears `quota_exceeded`)."""
        self._persisted[user_id] = KeyStatus.VALID
        self._stop_recheck(user_id)
        if self._status.get(user_id) != LLMStatus.CONNECTED:
            self._status[user_id] = LLMStatus.CONNECTED
            self._bus.publish(llm_status(user_id, LLMStatus.CONNECTED.value))

    async def shutdown(self) -> None:
        for user_id in list(self._rechecks):
            self._stop_recheck(user_id)

    # --- persistence ---------------------------------------------------------------------------

    async def _persist_key_status(self, user_id: int, status: LLMStatus) -> None:
        key_status = _TO_KEY_STATUS.get(status)
        if key_status is None or self._persist is None:
            return
        if self._persisted.get(user_id) == key_status:
            return
        try:
            await self._persist(user_id, key_status)
            self._persisted[user_id] = key_status
        except Exception:
            log.exception("could not store the key status")

    # --- automatic re-check (US-39) -----------------------------------------------------------

    def _connections_changed(self, user_id: int, count: int) -> None:
        if count == 0:
            self._stop_recheck(user_id)
        elif self.get(user_id) in SHORT_LIVED:
            self._start_recheck(user_id)

    def _start_recheck(self, user_id: int) -> None:
        if self._checker is None or user_id in self._rechecks:
            return
        if self._bus.connections(user_id) == 0:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        task = loop.create_task(self._recheck_loop(user_id))
        self._rechecks[user_id] = task
        task.add_done_callback(
            lambda t: (
                self._rechecks.pop(user_id, None) if self._rechecks.get(user_id) is t else None
            )
        )

    def _stop_recheck(self, user_id: int) -> None:
        task = self._rechecks.pop(user_id, None)
        if task is not None and task is not _current_task():
            task.cancel()

    async def _recheck_loop(self, user_id: int) -> None:
        attempt = 0
        while self.get(user_id) in SHORT_LIVED and self._bus.connections(user_id) > 0:
            delay = (
                RECHECK_DELAYS_S[attempt] if attempt < len(RECHECK_DELAYS_S) else RECHECK_EVERY_S
            )
            attempt += 1
            await self._sleep(delay)
            if self._checker is None or self._bus.connections(user_id) == 0:
                return
            with contextlib.suppress(Exception):
                status = await self._checker(user_id)
                await self.report(user_id, status, source="check")


def _current_task() -> asyncio.Task[object] | None:
    try:
        return asyncio.current_task()
    except RuntimeError:
        return None

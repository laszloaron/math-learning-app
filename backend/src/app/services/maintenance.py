"""`Maintenance` (docs/backend.md §6.6, §3.0; architecture.md §9 "Backups").

Daily, and once shortly after startup:
- a SQLite backup with `VACUUM INTO` to `data/backups/app-YYYYMMDD-HHMMSS.db`, keeping the
  newest 7 (the encrypted API keys can't be read without `APP_ENCRYPTION_KEY`, B13);
- delete expired login sessions;
- delete used and expired invites older than 30 days (§3.0).
"""

import asyncio
import contextlib
import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import text

from app.db.database import Database
from app.db.models import utcnow
from app.db.uow import UnitOfWorkFactory

log = logging.getLogger(__name__)

INTERVAL_S = 24 * 3600.0
FIRST_RUN_DELAY_S = 60.0
KEEP_BACKUPS = 7
INVITE_RETENTION = timedelta(days=30)
BACKUP_GLOB = "app-*.db"


class Maintenance:
    def __init__(
        self,
        db: Database,
        uow: UnitOfWorkFactory,
        backup_dir: Path,
        *,
        interval_s: float = INTERVAL_S,
        first_delay_s: float = FIRST_RUN_DELAY_S,
        now: Callable[[], datetime] = utcnow,
    ) -> None:
        self.db = db
        self.uow = uow
        self.backup_dir = backup_dir
        self.interval_s = interval_s
        self.first_delay_s = first_delay_s
        self.now = now
        self._task: asyncio.Task[None] | None = None

    async def backup(self) -> Path:
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        target = self.backup_dir / f"app-{self.now():%Y%m%d-%H%M%S}.db"
        if target.exists():
            return target
        # VACUUM can't run inside a transaction: use a plain connection in autocommit mode.
        async with self.db.engine.connect() as conn:
            conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
            await conn.execute(text("VACUUM INTO :path"), {"path": str(target)})
        for old in sorted(self.backup_dir.glob(BACKUP_GLOB), reverse=True)[KEEP_BACKUPS:]:
            old.unlink(missing_ok=True)
        log.info("backup written: %s (%d kB)", target.name, target.stat().st_size // 1024)
        return target

    async def cleanup(self) -> None:
        now = self.now()
        async with self.uow.write() as uow:
            await uow.sessions.delete_expired(now)
            await uow.invites.delete_old(now - INVITE_RETENTION)
            await uow.commit()

    async def run_once(self) -> None:
        await self.cleanup()
        await self.backup()

    def start(self) -> None:
        self._task = asyncio.create_task(self._loop(), name="maintenance")

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._task
        self._task = None

    async def _loop(self) -> None:
        await asyncio.sleep(self.first_delay_s)
        while True:
            try:
                await self.run_once()
            except asyncio.CancelledError:
                raise
            except Exception:  # retried at the next run
                log.exception("maintenance run failed")
            await asyncio.sleep(self.interval_s)

"""`AccountService` (docs/backend.md §3.0, §6.6; architecture.md §5 "API keys", "LLM status";
US-39, US-43 - US-46)."""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.db.models import UserApiKey, utcnow
from app.db.uow import UnitOfWorkFactory
from app.domain.enums import KeyStatus, LLMStatus
from app.domain.errors import Invalid, NotAuthenticated
from app.jobs.runner import JobRunner
from app.llm.catalog import ModelCatalog
from app.llm.errors import LLMError
from app.llm.factory import LLMFactory
from app.llm.status import LLMStatusTracker
from app.llm.vault import KeyVault
from app.services.auth import AuthService
from app.services.media import MediaStore
from app.services.models import ModelService

log = logging.getLogger(__name__)

RECHECK_AFTER = timedelta(minutes=10)
MAX_KEY_CHARS = 512
WRONG_PASSWORD = "The password is wrong."


@dataclass
class KeyInfo:
    provider: str
    last4: str
    verified_at: datetime


@dataclass
class SettingsView:
    small_tasks_model: str | None
    checking_model: str | None
    last_models: dict[str, str]
    small_tasks_default: str | None
    checking_default: str | None
    key: KeyInfo | None
    providers: list[tuple[str, str]]  # (id, label) of the enabled providers, for the key form


class AccountService:
    def __init__(
        self,
        *,
        uow: UnitOfWorkFactory,
        factory: LLMFactory,
        catalog: ModelCatalog,
        vault: KeyVault,
        tracker: LLMStatusTracker,
        models: ModelService,
        runner: JobRunner,
        media: MediaStore,
        auth: AuthService,
        now: Callable[[], datetime] = utcnow,
    ) -> None:
        self.uow = uow
        self.factory = factory
        self.catalog = catalog
        self.vault = vault
        self.tracker = tracker
        self.models = models
        self.runner = runner
        self.media = media
        self.auth = auth
        self.now = now
        self._background: set[asyncio.Task[None]] = set()

    # --- the tracker's callbacks (wired in the container) -------------------------------------

    async def check_key(self, user_id: int) -> LLMStatus:
        """`GET /v1/models` with the learner's key (free). Used by the automatic re-check and
        by *Check again*."""
        try:
            provider, key = await self.factory.key_for(user_id)
            await self.factory.for_key(provider, key).list_models()
        except LLMError as exc:
            return exc.status or LLMStatus.PROVIDER_UNREACHABLE
        async with self.uow.write() as uow:
            row = await uow.keys.get(user_id)
            if row is not None:
                row.verified_at = self.now()
                await uow.commit()
        return LLMStatus.CONNECTED

    async def persist_key_status(self, user_id: int, status: KeyStatus) -> None:
        async with self.uow.write() as uow:
            row = await uow.keys.get(user_id)
            if row is not None and row.status != status:
                row.status = status
                await uow.commit()

    # --- API key (US-43, US-44) ---------------------------------------------------------------

    async def save_api_key(self, user_id: int, provider: str, key: str) -> KeyInfo:
        key = key.strip()
        if not key or len(key) > MAX_KEY_CHARS:
            raise Invalid("Paste the whole API key.")
        if self.catalog.provider(provider) is None:
            raise Invalid(f"Unknown provider {provider}.")
        # Verify first (free): an invalid key is not saved, and the old one stays (§3.0).
        await self.factory.for_key(provider, key).list_models()
        now = self.now()
        async with self.uow.write() as uow:
            row = await uow.keys.get(user_id)
            if row is None:
                row = UserApiKey(user_id=user_id)
                uow.keys.add(row)
            row.provider = provider
            row.key_encrypted = self.vault.encrypt(key)
            row.key_last4 = self.vault.last4(key)
            row.status = KeyStatus.VALID
            row.verified_at = now
            await uow.commit()
        self.models.forget(user_id)
        await self.tracker.report(user_id, LLMStatus.CONNECTED, "key_saved")
        return KeyInfo(provider=provider, last4=self.vault.last4(key), verified_at=now)

    async def delete_api_key(self, user_id: int) -> None:
        async with self.uow.write() as uow:
            await uow.keys.delete(user_id)
            await uow.commit()
        self.models.forget(user_id)
        self.tracker.forget(user_id)

    async def key_info(self, user_id: int) -> KeyInfo | None:
        async with self.uow.read() as uow:
            row = await uow.keys.get(user_id)
            if row is None:
                return None
            return KeyInfo(row.provider, row.key_last4, row.verified_at)

    # --- LLM status (US-39) -------------------------------------------------------------------

    async def llm_status(self, user_id: int) -> LLMStatus:
        """The status for the first page load. A key whose last check is older than 10 minutes
        is re-verified in the background; the result comes through SSE (architecture.md §5)."""
        info = await self.key_info(user_id)
        if info is None:
            return LLMStatus.NO_KEY
        if self.now() - info.verified_at > RECHECK_AFTER:
            task = asyncio.create_task(self._recheck(user_id))
            self._background.add(task)
            task.add_done_callback(self._background.discard)
        return self.tracker.get(user_id)

    async def _recheck(self, user_id: int) -> None:
        try:
            await self.tracker.report(user_id, await self.check_key(user_id), "check")
        except Exception:
            log.exception("background key check failed")

    async def check_llm_status(self, user_id: int) -> LLMStatus:
        """*Check again*: runs the check now; the only check that may clear `quota_exceeded`
        (the learner says they added credit)."""
        if await self.key_info(user_id) is None:
            self.tracker.forget(user_id)
            return LLMStatus.NO_KEY
        status = await self.check_key(user_id)
        await self.tracker.report(user_id, status, "manual")
        return self.tracker.get(user_id)

    # --- settings (US-46) ---------------------------------------------------------------------

    async def get_settings(self, user_id: int) -> SettingsView:
        async with self.uow.write() as uow:  # write: creates the row if it is missing
            settings = await uow.keys.settings(user_id)
            small, checking = settings.small_tasks_model, settings.checking_model
            last = dict(settings.last_models or {})
            await uow.commit()
        key = await self.key_info(user_id)
        default = None
        if key is not None:
            model = self.catalog.default_for(key.provider, "small")
            default = model.id if model else None
            # A model that disappeared from the catalog falls back to the default (§3.0).
            if small and self.catalog.get(key.provider, small) is None:
                small = None
            if checking and self.catalog.get(key.provider, checking) is None:
                checking = None
        providers = [(p.id, p.label or p.id) for p in self.catalog.providers.values()]
        return SettingsView(small, checking, last, default, default, key, providers)

    async def update_settings(
        self, user_id: int, small_tasks_model: str | None, checking_model: str | None
    ) -> SettingsView:
        for model in (small_tasks_model, checking_model):
            if model is not None:
                await self.models.check_model(user_id, model)
        async with self.uow.write() as uow:
            settings = await uow.keys.settings(user_id)
            settings.small_tasks_model = small_tasks_model
            settings.checking_model = checking_model
            await uow.commit()
        return await self.get_settings(user_id)

    # --- account deletion (US-45) -------------------------------------------------------------

    async def delete_account(self, user_id: int, password: str) -> None:
        async with self.uow.read() as uow:
            user = await uow.users.get(user_id)
            if user is None:
                raise NotAuthenticated()
            password_hash = user.password_hash
        if not await self.auth.verify_password(password_hash, password):
            raise Invalid(WRONG_PASSWORD)
        await self.delete_user(user_id)

    async def delete_user(self, user_id: int) -> None:
        """Also the owner's `delete-user` command. Cancel every job (and await), delete the
        user row (the cascade removes everything below it), commit, then the video folders."""
        async with self.uow.read() as uow:
            job_ids = await uow.jobs.active_ids_for_user(user_id)
        for job_id in job_ids:
            await self.runner.cancel(job_id)
        async with self.uow.write() as uow:
            video_ids = await uow.videos.ids_for_user(user_id)
            user = await uow.users.get(user_id)
            if user is not None:
                await uow.users.delete(user)
            await uow.commit()
        for video_id in video_ids:
            await self.media.delete_video_dir(video_id)
        self.models.forget(user_id)
        self.tracker.forget(user_id)

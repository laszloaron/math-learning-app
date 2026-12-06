"""`ModelService` (docs/backend.md §6.6, architecture.md §5 "Model catalog and model selection"):
the models a learner can choose = the catalog models of their key's provider ∩ the key's
`GET /v1/models`, cached per learner for 10 minutes."""

import time
from collections.abc import Callable
from dataclasses import dataclass

from app.db.uow import UnitOfWorkFactory
from app.domain.enums import LLMStatus, ModelPanel
from app.llm.catalog import ModelCatalog, ModelInfo
from app.llm.errors import LLMError, LLMModelUnavailable
from app.llm.factory import LLMFactory
from app.llm.status import LLMStatusTracker

CACHE_S = 600.0

Role = str  # "small" | "checking"


@dataclass
class Available:
    provider: str
    models: list[ModelInfo]
    small_default: ModelInfo | None
    checking_default: ModelInfo | None


class ModelService:
    def __init__(
        self,
        *,
        factory: LLMFactory,
        catalog: ModelCatalog,
        tracker: LLMStatusTracker,
        uow: UnitOfWorkFactory,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.factory = factory
        self.catalog = catalog
        self.tracker = tracker
        self.uow = uow
        self.clock = clock
        self._cache: dict[int, tuple[float, str, list[ModelInfo]]] = {}

    def forget(self, user_id: int) -> None:
        """The key changed: list again."""
        self._cache.pop(user_id, None)

    async def available_models(self, user_id: int) -> Available:
        cached = self._cache.get(user_id)
        if cached and self.clock() - cached[0] < CACHE_S:
            _, provider, models = cached
        else:
            provider, key = await self.factory.key_for(user_id)
            client = self.factory.for_key(provider, key)
            # The list is a check of the key (architecture.md §5 "LLM status", sources): its
            # result goes to the status, so a failed model check doesn't leave it `connected`.
            try:
                ids = set(await client.list_models())
            except LLMError as exc:
                if exc.status is not None:
                    await self.tracker.report(user_id, exc.status, "check")
                raise
            await self.tracker.report(user_id, LLMStatus.CONNECTED, "check")
            models = self.catalog.available(provider, ids)
            self._cache[user_id] = (self.clock(), provider, models)
        default = self.catalog.default_for(provider, "small", models) if models else None
        return Available(provider, models, default, default)

    async def check_model(self, user_id: int, model: str) -> ModelInfo:
        """A model the learner's key can't use is a 422 (§6.6 "Model choice")."""
        available = await self.available_models(user_id)
        info = next((m for m in available.models if m.id == model), None)
        if info is None:
            raise LLMModelUnavailable(model)
        return info

    async def remember(self, user_id: int, panel: ModelPanel, model: str) -> None:
        """`user_settings.last_models[panel]`, to preselect the dropdown next time."""
        async with self.uow.write() as uow:
            settings = await uow.keys.settings(user_id)
            settings.last_models = {**(settings.last_models or {}), str(panel): model}
            await uow.commit()

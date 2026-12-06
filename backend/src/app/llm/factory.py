"""`LLMFactory` (docs/backend.md §6.2): the only way to get an LLM.

`for_step(user_id, step, model?)` resolves the model (the learner's selection stored on the
resource for `selected` steps; `user_settings` or the catalog default for helper steps), loads
and decrypts the learner's key **per call, never cached** (a replaced or deleted key is never
used by new work; a running job keeps the `StepLLM` it started with), and returns a `StepLLM`.

`for_key(provider, key)` is used to verify a new key and to list the models a key can use.

All provider clients share one `httpx.AsyncClient` (connection pool); the key is per client.
"""

import openai

from app.db.database import Database
from app.db.models import UserApiKey, UserSettings
from app.db.repositories.llm_calls import LlmCallRepository
from app.llm.catalog import ModelCatalog, ModelInfo
from app.llm.errors import LLMError, LLMModelUnavailable, LLMNoKey
from app.llm.limits import LLMLimits
from app.llm.provider import DEFAULT_TIMEOUT_S, OpenAICompatProvider
from app.llm.status import LLMStatusTracker
from app.llm.step import StepLLM
from app.llm.steps import step_config
from app.llm.vault import KeyUnreadable, KeyVault

KEY_UNREADABLE = "Your saved API key can't be read anymore. Enter it again in the settings."


class LLMFactory:
    def __init__(
        self,
        *,
        db: Database,
        catalog: ModelCatalog,
        vault: KeyVault,
        limits: LLMLimits,
        tracker: LLMStatusTracker,
        call_log: LlmCallRepository | None,
        log_payloads: bool = False,
        timeout_s: float = DEFAULT_TIMEOUT_S,
    ) -> None:
        self.db = db
        self.catalog = catalog
        self.vault = vault
        self.limits = limits
        self.tracker = tracker
        self.call_log = call_log
        self.log_payloads = log_payloads
        self.timeout_s = timeout_s
        # The SDK's own client class (it is built on httpx2, not httpx).
        self.http = openai.DefaultAsyncHttpxClient(timeout=timeout_s)

    async def close(self) -> None:
        await self.http.aclose()

    def for_key(self, provider_id: str, key: str) -> OpenAICompatProvider:
        config = self.catalog.provider(provider_id)
        if config is None:
            raise LLMError(f"Unknown provider {provider_id}.")
        return OpenAICompatProvider(config, key, timeout_s=self.timeout_s, http_client=self.http)

    async def key_for(self, user_id: int) -> tuple[str, str]:
        """(provider, decrypted key) of the learner. Raises `LLMNoKey`."""
        async with self.db.session() as session:
            row = await session.get(UserApiKey, user_id)
            if row is None:
                raise LLMNoKey()
            provider, token = row.provider, row.key_encrypted
        try:
            return provider, self.vault.decrypt(token)
        except KeyUnreadable:
            raise LLMNoKey(KEY_UNREADABLE) from None

    async def resolve_model(
        self, user_id: int, provider_id: str, step: str, model: str | None
    ) -> ModelInfo:
        role = step_config(step).role
        if role == "selected":
            if model is None:
                raise ValueError(f"step {step} needs the model stored on the resource")
            info = self.catalog.get(provider_id, model)
            if info is None:
                raise LLMModelUnavailable(model)
            return info
        chosen = model
        if chosen is None:
            async with self.db.session() as session:
                settings = await session.get(UserSettings, user_id)
                if settings is not None:
                    chosen = (
                        settings.small_tasks_model if role == "small" else settings.checking_model
                    )
        info = self.catalog.get(provider_id, chosen) if chosen else None
        if info is None:  # unset, or no longer in the catalog: the catalog default
            info = self.catalog.default_for(provider_id, "small")
        if info is None:
            raise LLMModelUnavailable(chosen or "default")
        return info

    async def for_step(self, user_id: int, step: str, model: str | None = None) -> StepLLM:
        provider_id, key = await self.key_for(user_id)
        info = await self.resolve_model(user_id, provider_id, step, model)
        return StepLLM(
            step=step,
            model=info,
            provider=self.for_key(provider_id, key),
            user_id=user_id,
            limits=self.limits,
            tracker=self.tracker,
            call_log=self.call_log,
            log_payloads=self.log_payloads,
        )

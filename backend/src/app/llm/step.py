"""`StepLLM`: one learner, one step, one model (docs/backend.md §6.2). Holds the call handling,
written once for every provider:

- the per-learner and global concurrency limits;
- the one retry rule of architecture.md §5: timeout / rate limit / 5xx → up to 3 retries with
  backoff; a schema error (invalid JSON, failed Pydantic validation, cut-off answer) → 1 retry;
  `key_invalid` and `quota_exceeded` never (they can't fix themselves);
- Pydantic validation of structured output;
- one `llm_calls` row per attempt, with tokens and cost (payloads only with LLM_LOG_PAYLOADS);
- the learner's status after the call.
"""

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from app.db.models import LlmCall
from app.db.repositories.llm_calls import LlmCallRepository
from app.domain.enums import CallOutcome, LLMStatus
from app.llm.catalog import ModelInfo
from app.llm.context import current_job_id
from app.llm.errors import LLMBadOutput, LLMError
from app.llm.limits import LLMLimits
from app.llm.provider import OpenAICompatProvider, map_error
from app.llm.schema import strict_schema
from app.llm.status import LLMStatusTracker
from app.llm.steps import step_config
from app.llm.types import GenerationSettings, Prompt, RawResult

log = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

TRANSIENT_RETRIES = 3
SCHEMA_RETRIES = 1
BACKOFF_S = (2.0, 5.0, 12.0)

Sleep = Callable[[float], Awaitable[None]]


class StepLLM:
    def __init__(
        self,
        *,
        step: str,
        model: ModelInfo,
        provider: OpenAICompatProvider,
        user_id: int,
        limits: LLMLimits,
        tracker: LLMStatusTracker,
        call_log: LlmCallRepository | None,
        log_payloads: bool = False,
        settings: GenerationSettings | None = None,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self.step = step
        self.model = model
        self._provider = provider
        self._user_id = user_id
        self._limits = limits
        self._tracker = tracker
        self._log = call_log
        self._log_payloads = log_payloads
        self._settings = settings or step_config(step).settings
        self._sleep = sleep

    async def generate(self, prompt: Prompt) -> str:
        result = await self._call(prompt, None, lambda raw: raw.text)
        return result

    async def generate_structured(
        self, prompt: Prompt, schema: type[T], check: Callable[[T], None] | None = None
    ) -> T:
        """`check` raises `ValueError` when the fields don't fit together (e.g. stage 0's
        status and title); that counts as a schema error and is retried once like one."""
        json_schema = (schema.__name__, strict_schema(schema))

        def parse(raw: RawResult) -> T:
            try:
                value = schema.model_validate_json(raw.text)
                if check is not None:
                    check(value)
                return value
            except (ValidationError, ValueError) as exc:
                raise LLMBadOutput(f"The answer did not match {schema.__name__}.") from exc

        return await self._call(prompt, json_schema, parse)

    async def _call(
        self,
        prompt: Prompt,
        json_schema: tuple[str, dict[str, Any]] | None,
        parse: Callable[[RawResult], Any],
    ) -> Any:
        args = self._provider.request(self.model, prompt, self._settings, json_schema)
        transient_left, schema_left = TRANSIENT_RETRIES, SCHEMA_RETRIES
        attempt = 0
        while True:
            attempt += 1
            started = time.monotonic()
            raw: RawResult | None = None
            try:
                async with self._limits.acquire(self._user_id):
                    raw = await self._provider.chat(args)
                value = parse(raw)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                error = map_error(exc)
                await self._record(prompt, args, raw, started, error.outcome)
                if isinstance(error, LLMBadOutput) and schema_left > 0:
                    schema_left -= 1
                    continue
                if error.retryable and transient_left > 0:
                    transient_left -= 1
                    await self._sleep(BACKOFF_S[min(attempt - 1, len(BACKOFF_S) - 1)])
                    continue
                if error.status is not None:
                    await self._tracker.report(self._user_id, error.status, "call")
                raise error from exc
            await self._record(prompt, args, raw, started, CallOutcome.OK)
            await self._tracker.report(self._user_id, LLMStatus.CONNECTED, "call")
            return value

    async def _record(
        self,
        prompt: Prompt,
        args: dict[str, Any],
        raw: RawResult | None,
        started: float,
        outcome: CallOutcome,
    ) -> None:
        usage = raw.usage if raw else None
        log.info(
            "llm %s %s/%s: %s in %d ms, tokens %s→%s (job %s, user %s)",
            self.step,
            self._provider.id,
            self.model.id,
            outcome.value,
            int((time.monotonic() - started) * 1000),
            usage.input_tokens if usage else "-",
            usage.output_tokens if usage else "-",
            current_job_id.get(),
            self._user_id,
        )
        if self._log is None:
            return
        row = LlmCall(
            job_id=current_job_id.get(),
            user_id=self._user_id,
            step=self.step,
            provider=self._provider.id,
            model=self.model.id,
            prompt_version=prompt.version,
            input_tokens=usage.input_tokens if usage else None,
            output_tokens=usage.output_tokens if usage else None,
            cost_usd=self.model.cost_usd(
                usage.input_tokens if usage else None, usage.output_tokens if usage else None
            ),
            latency_ms=int((time.monotonic() - started) * 1000),
            outcome=outcome,
            request_json=json.dumps(args, ensure_ascii=False) if self._log_payloads else None,
            response_text=(raw.text if raw else None) if self._log_payloads else None,
        )
        try:
            await self._log.add(row)
        except Exception:  # the log must never break a learner's call
            log.exception("could not write the llm_calls row")


__all__ = ["LLMError", "StepLLM"]

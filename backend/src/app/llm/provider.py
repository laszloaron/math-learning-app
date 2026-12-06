"""`OpenAICompatProvider` (docs/architecture.md §5, backend.md §6.2): the one provider class.

It wraps `openai.AsyncOpenAI(base_url, api_key, max_retries=0)`: the retry policy lives in
`StepLLM` only, which knows that `insufficient_quota` must not be retried. It sends only the
settings the catalog says the model accepts, and maps the SDK's errors to `LLMError`.
"""

from typing import Any

import httpx
import openai

from app.llm.catalog import ModelInfo, ProviderConfig
from app.llm.errors import (
    LLMBadOutput,
    LLMError,
    LLMKeyInvalid,
    LLMQuotaExceeded,
    LLMRateLimited,
    LLMTimeout,
    LLMUnreachable,
)
from app.llm.types import GenerationSettings, Prompt, RawResult, Usage

DEFAULT_TIMEOUT_S = 180.0


def map_error(exc: Exception) -> LLMError:
    if isinstance(exc, LLMError):
        return exc
    if isinstance(exc, openai.APITimeoutError):
        return LLMTimeout()
    if isinstance(exc, openai.APIConnectionError):
        return LLMUnreachable()
    if isinstance(exc, openai.AuthenticationError | openai.PermissionDeniedError):
        return LLMKeyInvalid()
    if isinstance(exc, openai.RateLimitError):
        if _code(exc) == "insufficient_quota":
            return LLMQuotaExceeded()
        return LLMRateLimited()
    if isinstance(exc, openai.InternalServerError):
        return LLMUnreachable()
    if isinstance(exc, openai.APIStatusError):
        if exc.status_code >= 500:
            return LLMUnreachable()
        # 400/404/422: our request or the model; not retryable, status unchanged.
        return LLMError(f"The provider refused the request ({exc.status_code}).")
    if isinstance(exc, httpx.TimeoutException):
        return LLMTimeout()
    if isinstance(exc, httpx.HTTPError):
        return LLMUnreachable()
    return LLMError("The LLM call failed.")


def _code(exc: openai.APIStatusError) -> str | None:
    body = exc.body
    if isinstance(body, dict):
        error = body.get("error", body)
        if isinstance(error, dict):
            code = error.get("code") or error.get("type")
            return str(code) if code else None
    return getattr(exc, "code", None)


class OpenAICompatProvider:
    def __init__(
        self,
        config: ProviderConfig,
        api_key: str,
        *,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        http_client: openai.DefaultAsyncHttpxClient | None = None,
    ) -> None:
        self.config = config
        self.client = openai.AsyncOpenAI(
            base_url=config.base_url,
            api_key=api_key,
            max_retries=0,
            timeout=timeout_s,
            http_client=http_client,
        )

    @property
    def id(self) -> str:
        return self.config.id

    async def close(self) -> None:
        await self.client.close()

    async def list_models(self) -> list[str]:
        try:
            page = await self.client.models.list()
            return [m.id for m in page.data]
        except Exception as exc:
            raise map_error(exc) from exc

    def request(
        self,
        model: ModelInfo,
        prompt: Prompt,
        settings: GenerationSettings,
        schema: tuple[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """The `chat.completions.create` arguments (also what `LLM_LOG_PAYLOADS` logs)."""
        messages: list[dict[str, Any]] = [{"role": "system", "content": prompt.system}]
        messages += [{"role": m.role, "content": m.content} for m in prompt.messages]
        args: dict[str, Any] = {"model": model.id, "messages": messages}
        if model.temperature and settings.temperature is not None:
            args["temperature"] = settings.temperature
        if model.reasoning_effort and settings.reasoning_effort is not None:
            args["reasoning_effort"] = settings.reasoning_effort
        # For reasoning models the limit also counts the reasoning tokens: add the catalog's
        # allowance (explanation-pipeline.md §9).
        args["max_completion_tokens"] = settings.max_output_tokens + model.reasoning_allowance
        if schema is not None:
            name, json_schema = schema
            args["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": name, "strict": True, "schema": json_schema},
            }
        return args

    async def chat(self, args: dict[str, Any]) -> RawResult:
        try:
            completion = await self.client.chat.completions.create(**args)
        except Exception as exc:
            raise map_error(exc) from exc
        if not completion.choices:
            raise LLMBadOutput("The model returned no answer.")
        choice = completion.choices[0]
        text = choice.message.content or ""
        usage = Usage()
        if completion.usage is not None:
            usage = Usage(completion.usage.prompt_tokens, completion.usage.completion_tokens)
        if choice.finish_reason == "length":
            # Cut off by the output limit: a failed call, not a short answer (§9).
            raise LLMBadOutput("The model's answer was cut off.")
        if getattr(choice.message, "refusal", None):
            raise LLMBadOutput("The model refused to answer.")
        return RawResult(text=text, usage=usage, finish_reason=choice.finish_reason)

"""`OpenAICompatProvider` against a local fake HTTP server (backend.md §8): error mapping (401,
429 quota vs. rate limit, 5xx, timeout) and the settings per catalog entry.

The `openai` SDK's HTTP client is `httpx2`, which `respx` doesn't patch, so the fake server is an
`httpx2.MockTransport` given to the provider as its client: no global patching, no network."""

from collections.abc import Callable
from typing import Any

import httpx2
import openai
import pytest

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
from app.llm.provider import OpenAICompatProvider
from app.llm.types import GenerationSettings, Message, Prompt

BASE = "https://llm.test/v1"
PROMPT = Prompt(system="s", messages=[Message(role="user", content="u")])
REASONING = ModelInfo(
    id="r-model",
    provider="openai",
    label="R",
    tier="small",
    structured_output=True,
    vision=False,
    temperature=False,
    reasoning_effort=True,
    reasoning_allowance=4000,
)
CLASSIC = ModelInfo(
    id="c-model",
    provider="openai",
    label="C",
    tier="strong",
    structured_output=True,
    vision=False,
    temperature=True,
    reasoning_effort=False,
)
SETTINGS = GenerationSettings(temperature=0.3, reasoning_effort="low", max_output_tokens=1000)

Handler = Callable[[httpx2.Request], httpx2.Response]


def _completion(content: str = "hi", finish: str = "stop") -> dict[str, Any]:
    return {
        "id": "c1",
        "object": "chat.completion",
        "created": 0,
        "model": "m",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": finish,
            }
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }


def fake_server(handler: Handler) -> OpenAICompatProvider:
    client = openai.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler))
    return OpenAICompatProvider(ProviderConfig("openai", BASE), "sk-test", http_client=client)


def answer(status: int, body: dict[str, Any]) -> Handler:
    return lambda _request: httpx2.Response(status, json=body)


def test_settings_follow_the_catalog() -> None:
    provider = fake_server(answer(200, _completion()))
    args = provider.request(REASONING, PROMPT, SETTINGS)
    assert "temperature" not in args and args["reasoning_effort"] == "low"
    assert args["max_completion_tokens"] == 5000
    args = provider.request(CLASSIC, PROMPT, SETTINGS, ("Out", {"type": "object"}))
    assert args["temperature"] == 0.3 and "reasoning_effort" not in args
    assert args["response_format"]["json_schema"]["strict"] is True


async def test_success() -> None:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json=_completion())

    provider = fake_server(handler)
    result = await provider.chat(provider.request(CLASSIC, PROMPT, SETTINGS))
    assert result.text == "hi"
    assert (result.usage.input_tokens, result.usage.output_tokens) == (10, 5)
    assert str(seen[0].url) == f"{BASE}/chat/completions"
    assert seen[0].headers["authorization"] == "Bearer sk-test"


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (401, {"error": {"message": "bad key", "code": "invalid_api_key"}}, LLMKeyInvalid),
        (429, {"error": {"message": "quota", "code": "insufficient_quota"}}, LLMQuotaExceeded),
        (429, {"error": {"message": "slow down", "code": "rate_limit_exceeded"}}, LLMRateLimited),
        (500, {"error": {"message": "oops"}}, LLMUnreachable),
        (503, {"error": {"message": "busy"}}, LLMUnreachable),
        (400, {"error": {"message": "bad request"}}, LLMError),
    ],
)
async def test_error_mapping(status: int, body: dict[str, Any], error: type[LLMError]) -> None:
    provider = fake_server(answer(status, body))
    with pytest.raises(error) as excinfo:
        await provider.chat(provider.request(CLASSIC, PROMPT, SETTINGS))
    assert type(excinfo.value) is error


async def test_timeout() -> None:
    def slow(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("slow", request=request)

    provider = fake_server(slow)
    with pytest.raises(LLMTimeout):
        await provider.chat(provider.request(CLASSIC, PROMPT, SETTINGS))


async def test_cut_off_answer_is_bad_output() -> None:
    provider = fake_server(answer(200, _completion("partial", finish="length")))
    with pytest.raises(LLMBadOutput):
        await provider.chat(provider.request(CLASSIC, PROMPT, SETTINGS))


async def test_list_models() -> None:
    model = {"id": "a", "object": "model", "created": 0, "owned_by": "x"}
    provider = fake_server(answer(200, {"object": "list", "data": [model]}))
    assert await provider.list_models() == ["a"]

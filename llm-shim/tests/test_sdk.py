"""SDK compatibility (llm-shim.md §8): the real `openai.AsyncOpenAI` against the shim, in-process
(ASGI transport) with the fake CLI. Both output modes, and every error class the backend maps.

openai 3.x uses `httpx2`, so the in-process transport is httpx2's. max_retries=0 as in the
backend (architecture.md §5): the retry policy lives in the backend, not in the SDK.
"""

import json
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx2
import openai
import pytest

from conftest import BASE_URL, KEY, make_app, make_runner
from shim.cli import CliRunner

SCHEMA = {
    "type": "object",
    "properties": {"echo": {"type": "string"}},
    "required": ["echo"],
    "additionalProperties": False,
}
MESSAGES: Any = [
    {"role": "system", "content": "You are a math tutor."},
    {"role": "user", "content": "What is 2 + 2?"},
]


def sdk_client(runner: CliRunner | None = None, key: str = KEY) -> openai.AsyncOpenAI:
    app = make_app(runner=runner)
    http = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url=BASE_URL)
    return openai.AsyncOpenAI(
        api_key=key, base_url=f"{BASE_URL}/v1", http_client=http, max_retries=0
    )


@pytest.fixture
async def sdk() -> AsyncIterator[openai.AsyncOpenAI]:
    client = sdk_client()
    yield client
    await client.close()


def cli_error(result: str, status: int | None, subtype: str = "error") -> dict[str, Any]:
    return {
        "type": "result",
        "subtype": subtype,
        "is_error": True,
        "result": result,
        "api_error_status": status,
    }


async def test_plain_completion(sdk: openai.AsyncOpenAI) -> None:
    completion = await sdk.chat.completions.create(
        model="haiku", messages=MESSAGES, reasoning_effort="low"
    )
    assert completion.choices[0].message.content == "echo: What is 2 + 2?"
    assert completion.choices[0].finish_reason == "stop"
    assert completion.model == "claude-haiku-test"
    assert completion.usage is not None
    assert completion.usage.prompt_tokens == 1475
    assert completion.usage.completion_tokens == 52


async def test_structured_completion(sdk: openai.AsyncOpenAI) -> None:
    completion = await sdk.chat.completions.create(
        model="sonnet",
        messages=MESSAGES,
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "echo", "strict": True, "schema": SCHEMA},
        },
    )
    content = completion.choices[0].message.content
    assert content is not None
    assert json.loads(content) == {"echo": "What is 2 + 2?"}


async def test_list_models(sdk: openai.AsyncOpenAI) -> None:
    models = await sdk.models.list()
    assert [m.id for m in models.data] == ["haiku", "sonnet", "opus"]


@pytest.mark.parametrize(
    ("stdout", "exception", "code"),
    [
        (cli_error("OAuth token has expired", 401), openai.AuthenticationError, "invalid_api_key"),
        (
            cli_error("Claude AI usage limit reached|1764990000", 429),
            openai.RateLimitError,
            "insufficient_quota",
        ),
        (cli_error("rate limited", 429), openai.RateLimitError, "rate_limit_exceeded"),
        (cli_error("Overloaded", 529), openai.InternalServerError, "overloaded"),
        (cli_error("refused", None, "error_during_execution"), openai.InternalServerError, None),
        ("not json at all", openai.InternalServerError, None),
    ],
)
async def test_cli_errors_raise_the_sdk_exception(
    sdk: openai.AsyncOpenAI,
    script: Callable[..., None],
    stdout: Any,
    exception: type[openai.APIStatusError],
    code: str | None,
) -> None:
    script(stdout=stdout, exit=1)
    with pytest.raises(exception) as excinfo:
        await sdk.chat.completions.create(model="haiku", messages=MESSAGES)
    if code is not None:
        assert excinfo.value.code == code


async def test_wrong_key_is_authentication_error() -> None:
    client = sdk_client(key="wrong-" + "x" * 32)
    with pytest.raises(openai.AuthenticationError):
        await client.chat.completions.create(model="haiku", messages=MESSAGES)
    await client.close()


async def test_unknown_model_is_not_found(sdk: openai.AsyncOpenAI) -> None:
    with pytest.raises(openai.NotFoundError):
        await sdk.chat.completions.create(model="gpt-5", messages=MESSAGES)


async def test_unsupported_parameter_is_bad_request(sdk: openai.AsyncOpenAI) -> None:
    with pytest.raises(openai.BadRequestError) as excinfo:
        await sdk.chat.completions.create(model="haiku", messages=MESSAGES, n=2)
    assert excinfo.value.code == "unsupported_parameter"


async def test_timeout_is_a_5xx(script: Callable[..., None]) -> None:
    script(sleep=30)
    client = sdk_client(runner=make_runner(timeout_s=2))
    with pytest.raises(openai.InternalServerError) as excinfo:
        await client.chat.completions.create(model="haiku", messages=MESSAGES)
    assert excinfo.value.status_code == 504
    await client.close()

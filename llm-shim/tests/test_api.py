"""The endpoints: happy path, response mapping and request validation (llm-shim.md §3, S5, S6)."""

import asyncio
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from conftest import (
    BASE_URL,
    CLI_VERSION,
    auth_headers,
    chat_body,
    make_app,
    make_runner,
    make_settings,
    wait_gone,
)
from shim.cli import CliCall
from shim.main import ClientDisconnected, run_unless_disconnected
from shim.schemas import MAX_SCHEMA_CHARS

SCHEMA = {
    "type": "object",
    "properties": {"echo": {"type": "string"}},
    "required": ["echo"],
    "additionalProperties": False,
}


def json_schema_format(schema: dict[str, Any] = SCHEMA) -> dict[str, Any]:
    return {"type": "json_schema", "json_schema": {"name": "x", "strict": True, "schema": schema}}


# --- happy path ------------------------------------------------------------------------------


def test_plain_completion(client: TestClient, record: Callable[[], dict[str, Any]]) -> None:
    response = client.post("/v1/chat/completions", json=chat_body("What is 2 + 2?"))

    assert response.status_code == 200
    body = response.json()
    assert body["object"] == "chat.completion"
    assert body["id"].startswith("chatcmpl-shim-")
    assert isinstance(body["created"], int)
    assert body["model"] == "claude-haiku-test"  # the single key of modelUsage
    choice = body["choices"][0]
    assert choice["index"] == 0
    assert choice["finish_reason"] == "stop"
    assert choice["message"] == {
        "role": "assistant",
        "content": "echo: What is 2 + 2?",
        "refusal": None,
    }
    assert body["usage"] == {
        "prompt_tokens": 2 + 1473 + 0,
        "completion_tokens": 52,
        "total_tokens": 1475 + 52,
        "prompt_tokens_details": {"cached_tokens": 0},
    }
    seen = record()
    assert seen["system"] == "You are a math tutor."
    assert seen["stdin"] == "What is 2 + 2?"


def test_structured_output_is_the_cli_structured_output(
    client: TestClient, record: Callable[[], dict[str, Any]]
) -> None:
    response = client.post(
        "/v1/chat/completions", json=chat_body("hi", response_format=json_schema_format())
    )
    assert response.status_code == 200
    assert json.loads(response.json()["choices"][0]["message"]["content"]) == {"echo": "hi"}
    argv = record()["argv"]
    assert json.loads(argv[argv.index("--json-schema") + 1]) == SCHEMA


def test_missing_structured_output_passes_the_raw_text(
    client: TestClient, script: Callable[..., None]
) -> None:
    # S5: the backend's own validation and schema-error retry must run in dev too.
    script(stdout={"type": "result", "subtype": "success", "is_error": False, "result": "{bad"})
    response = client.post(
        "/v1/chat/completions", json=chat_body(response_format=json_schema_format())
    )
    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "{bad"


def test_text_response_format_is_plain(
    client: TestClient, record: Callable[[], dict[str, Any]]
) -> None:
    response = client.post("/v1/chat/completions", json=chat_body(response_format={"type": "text"}))
    assert response.status_code == 200
    assert "--json-schema" not in record()["argv"]


def test_developer_role_counts_as_system(
    client: TestClient, record: Callable[[], dict[str, Any]]
) -> None:
    body = {
        "model": "haiku",
        "messages": [
            {"role": "developer", "content": "Dev rules."},
            {
                "role": "user",
                "content": [{"type": "text", "text": "part 1"}, {"type": "text", "text": "part 2"}],
            },
        ],
    }
    assert client.post("/v1/chat/completions", json=body).status_code == 200
    seen = record()
    assert seen["system"] == "Dev rules."
    assert seen["stdin"] == "part 1\npart 2"


def test_history_is_sent_as_a_transcript(
    client: TestClient, record: Callable[[], dict[str, Any]]
) -> None:
    body = {
        "model": "sonnet",
        "messages": [
            {"role": "user", "content": "Q1"},
            {"role": "assistant", "content": "A1"},
            {"role": "user", "content": "Q2"},
        ],
    }
    assert client.post("/v1/chat/completions", json=body).status_code == 200
    seen = record()
    assert seen["stdin"].startswith("<conversation>\n")
    assert '<turn role="assistant">A1</turn>' in seen["stdin"]
    assert seen["argv"][seen["argv"].index("--model") + 1] == "sonnet"


@pytest.mark.parametrize(
    ("effort", "flag"),
    [("minimal", "low"), ("low", "low"), ("medium", "medium"), ("high", "high"), (None, None)],
)
def test_reasoning_effort_maps_to_effort(
    client: TestClient, record: Callable[[], dict[str, Any]], effort: str | None, flag: str | None
) -> None:
    extra = {"reasoning_effort": effort} if effort else {}
    assert client.post("/v1/chat/completions", json=chat_body(**extra)).status_code == 200
    argv = record()["argv"]
    if flag is None:
        assert "--effort" not in argv
    else:
        assert argv[argv.index("--effort") + 1] == flag


def test_ignored_fields_are_accepted(client: TestClient) -> None:
    body = chat_body(
        temperature=0.2,
        top_p=0.9,
        max_tokens=100,
        max_completion_tokens=100,
        seed=1,
        user="u",
        metadata={"a": "b"},
        n=1,
        stream=False,
        logprobs=False,
        some_future_sdk_field=True,
    )
    assert client.post("/v1/chat/completions", json=body).status_code == 200


def test_models(client: TestClient) -> None:
    response = client.get("/v1/models")
    assert response.status_code == 200
    assert response.json() == {
        "object": "list",
        "data": [
            {"id": m, "object": "model", "created": 0, "owned_by": "anthropic"}
            for m in ("haiku", "sonnet", "opus")
        ],
    }


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {
        "status": "ok",
        "cli_version": CLI_VERSION,
        "in_flight": 0,
        "queued": 0,
    }


# --- request validation (§3) -------------------------------------------------------------------


def _image_body() -> dict[str, Any]:
    return {
        "model": "haiku",
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "what is this?"},
                    {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA"}},
                ],
            }
        ],
    }


@pytest.mark.parametrize(
    ("body", "status", "code", "param"),
    [
        (chat_body() | {"model": "gpt-5"}, 404, "model_not_found", "model"),
        (_image_body(), 400, "unsupported_content", "messages[0].content"),
        (chat_body(stream=True), 400, "unsupported_parameter", "stream"),
        (chat_body(n=2), 400, "unsupported_parameter", "n"),
        (chat_body(tools=[{"type": "function"}]), 400, "unsupported_parameter", "tools"),
        (chat_body(tool_choice="auto"), 400, "unsupported_parameter", "tool_choice"),
        (chat_body(functions=[{"name": "f"}]), 400, "unsupported_parameter", "functions"),
        (chat_body(logprobs=True), 400, "unsupported_parameter", "logprobs"),
        (
            chat_body(response_format={"type": "json_object"}),
            400,
            "unsupported_parameter",
            "response_format",
        ),
        (chat_body(reasoning_effort="extreme"), 400, None, "reasoning_effort"),
        (
            {"model": "haiku", "messages": [{"role": "tool", "content": "x"}]},
            400,
            "unsupported_parameter",
            "messages[0].role",
        ),
        (
            {"model": "haiku", "messages": [{"role": "system", "content": "x"}]},
            400,
            None,
            "messages",
        ),
        (
            {
                "model": "haiku",
                "messages": [
                    {"role": "user", "content": "q"},
                    {"role": "assistant", "content": "a"},
                ],
            },
            400,
            None,
            "messages",
        ),
    ],
)
def test_invalid_requests_are_refused(
    client: TestClient, body: dict[str, Any], status: int, code: str | None, param: str
) -> None:
    response = client.post("/v1/chat/completions", json=body)
    assert response.status_code == status
    error = response.json()["error"]
    assert error["code"] == code
    assert error["param"] == param
    assert error["type"] == "invalid_request_error"
    assert error["message"]


def test_schema_over_the_limit_is_refused(client: TestClient) -> None:
    big = {"type": "object", "description": "x" * MAX_SCHEMA_CHARS, "properties": {}}
    response = client.post(
        "/v1/chat/completions", json=chat_body(response_format=json_schema_format(big))
    )
    assert response.status_code == 400
    assert response.json()["error"]["param"] == "response_format"


def test_malformed_body_is_an_openai_shaped_400(client: TestClient) -> None:
    response = client.post("/v1/chat/completions", json={"model": "haiku"})
    assert response.status_code == 400
    assert response.json()["error"]["type"] == "invalid_request_error"


def test_unknown_path_is_openai_shaped(client: TestClient) -> None:
    response = client.get("/v1/embeddings")
    assert response.status_code == 404
    assert "error" in response.json()


# --- concurrency and disconnect (S9, §4) ----------------------------------------------------------


async def test_queue_timeout_answers_429(script: Callable[..., None]) -> None:
    script(sleep=3)
    app = make_app(make_settings(max_concurrency=1, queue_timeout_s=0.5))
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url=BASE_URL, headers=auth_headers(), timeout=30
    ) as http:
        first, second = await asyncio.gather(
            http.post("/v1/chat/completions", json=chat_body("one")),
            http.post("/v1/chat/completions", json=chat_body("two")),
        )
    statuses = sorted([first.status_code, second.status_code])
    assert statuses == [200, 429]
    busy = first if first.status_code == 429 else second
    assert busy.json()["error"]["code"] == "rate_limit_exceeded"


class _GoneRequest:
    """A request whose client has disconnected."""

    async def is_disconnected(self) -> bool:
        return True


async def test_client_disconnect_kills_the_cli(
    script: Callable[..., None], record_path: Path
) -> None:
    script(sleep=60, spawn_child=True)
    work = make_runner().run(CliCall(model="haiku", system_prompt="", stdin_text="q"))

    async def started_then_disconnect() -> None:
        # The first poll comes after poll_s: enough time for the fake CLI to start its child.
        await run_unless_disconnected(_GoneRequest(), work, poll_s=3)  # pyright: ignore[reportArgumentType]

    with pytest.raises(ClientDisconnected):
        await started_then_disconnect()
    seen = json.loads(record_path.read_text(encoding="utf-8"))
    assert wait_gone(seen["pid"])
    assert wait_gone(seen["child_pid"])

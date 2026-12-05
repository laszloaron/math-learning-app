"""Error mapping: one test per row of llm-shim.md §5 (S8), through the API with the fake CLI.

The usage-limit and logged-out shapes are not pinned yet (llm-shim.md §8): the texts below are
plausible stand-ins. Replace them with the real shapes the first time they happen.
"""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from conftest import BASE_URL, auth_headers, chat_body, make_app, make_runner
from shim.cli import CliRunner
from shim.errors import LOGIN_MESSAGE


def cli_error(result: str, status: int | None, subtype: str = "error") -> dict[str, Any]:
    return {
        "type": "result",
        "subtype": subtype,
        "is_error": True,
        "result": result,
        "api_error_status": status,
        "usage": {"input_tokens": 0, "output_tokens": 0},
    }


def post(client: TestClient) -> tuple[int, dict[str, Any]]:
    response = client.post("/v1/chat/completions", json=chat_body())
    return response.status_code, response.json()["error"]


def assert_openai_shape(error: dict[str, Any]) -> None:
    assert set(error) == {"type", "message", "code", "param"}
    assert error["message"]


@pytest.mark.parametrize("status", [401, 403])
def test_logged_out_cli_is_invalid_api_key(
    client: TestClient, script: Callable[..., None], status: int
) -> None:
    script(stdout=cli_error("OAuth token has expired", status), exit=1)
    code, error = post(client)
    assert code == 401
    assert error["code"] == "invalid_api_key"
    assert error["message"] == LOGIN_MESSAGE
    assert_openai_shape(error)


def test_login_prompt_instead_of_json_is_invalid_api_key(
    client: TestClient, script: Callable[..., None]
) -> None:
    script(stdout="Invalid API key · Please run /login", exit=1)
    code, error = post(client)
    assert code == 401
    assert error["message"] == LOGIN_MESSAGE


@pytest.mark.parametrize(
    "text",
    [
        "Claude AI usage limit reached|1764990000",
        "You've reached your usage limit. Your limit will reset at 5pm.",
    ],
)
def test_usage_limit_is_insufficient_quota(
    client: TestClient, script: Callable[..., None], text: str
) -> None:
    script(stdout=cli_error(text, 429), exit=1)
    code, error = post(client)
    assert code == 429
    assert error["code"] == "insufficient_quota"  # the backend never retries this
    assert error["type"] == "insufficient_quota"
    assert_openai_shape(error)


def test_transient_rate_limit_is_rate_limit_exceeded(
    client: TestClient, script: Callable[..., None]
) -> None:
    script(stdout=cli_error("Number of requests has exceeded your rate limit", 429), exit=1)
    code, error = post(client)
    assert code == 429
    assert error["code"] == "rate_limit_exceeded"


def test_overload_is_503(client: TestClient, script: Callable[..., None]) -> None:
    script(stdout=cli_error("Overloaded", 529), exit=1)
    code, error = post(client)
    assert code == 503
    assert error["type"] == "server_error"


def test_queue_full_is_rate_limit_exceeded() -> None:
    # Covered with real concurrency in test_api.test_queue_timeout_answers_429; here the
    # mapping alone: the limiter's ShimBusy becomes a retryable 429.
    from shim import errors

    error = errors.rate_limited("the shim is busy; try again")
    assert (error.status, error.code) == (429, "rate_limit_exceeded")


def test_timeout_is_504(script: Callable[..., None]) -> None:
    script(sleep=30)
    app = make_app(runner=make_runner(timeout_s=2))
    with TestClient(app, base_url=BASE_URL, headers=auth_headers()) as client:
        code, error = post(client)
    assert code == 504
    assert error["code"] == "timeout"
    assert_openai_shape(error)


def test_other_cli_error_is_500_with_the_subtype(
    client: TestClient, script: Callable[..., None]
) -> None:
    script(stdout=cli_error("The model refused", None, subtype="error_during_execution"), exit=1)
    code, error = post(client)
    assert code == 500
    assert error["type"] == "server_error"
    assert error["code"] == "error_during_execution"


def test_crash_without_json_is_500(client: TestClient, script: Callable[..., None]) -> None:
    script(stdout="", stderr="Segmentation fault", exit=139)
    code, error = post(client)
    assert code == 500
    assert error["type"] == "server_error"
    assert "139" in error["message"]


def test_nonzero_exit_with_a_success_result_is_500(
    client: TestClient, script: Callable[..., None]
) -> None:
    script(
        stdout={"type": "result", "subtype": "success", "is_error": False, "result": "x"}, exit=2
    )
    code, _ = post(client)
    assert code == 500


def test_missing_cli_is_500() -> None:
    runner = CliRunner(["claude-does-not-exist-4711"], timeout_s=5, allow_api_key=False)
    with TestClient(make_app(runner=runner), base_url=BASE_URL, headers=auth_headers()) as client:
        code, error = post(client)
    assert code == 500
    assert error["code"] == "cli_missing"


def test_bad_request_is_400(client: TestClient) -> None:
    response = client.post("/v1/chat/completions", json=chat_body(stream=True))
    assert response.status_code == 400
    assert_openai_shape(response.json()["error"])

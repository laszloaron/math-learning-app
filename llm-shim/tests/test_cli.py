"""cli.py and cli_output.py (llm-shim.md §2 S1-S4, S7, S9; §4; §8 pinned fields)."""

import asyncio
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from conftest import make_runner, wait_gone
from shim.cli import CliCall, CliRunner, CliStartError, CliTimeout, resolve_executable
from shim.cli_output import CliOutputError, parse_cli_output

SCHEMA = '{"type":"object","properties":{"answer":{"type":"integer"}},"required":["answer"]}'


def call(**overrides: Any) -> CliCall:
    values: dict[str, Any] = {
        "model": "haiku",
        "system_prompt": "You are a math tutor. ő ≈ π",
        "stdin_text": "What is 2 + 2? ∑ ő",
    }
    return CliCall(**{**values, **overrides})


async def test_flags_stdin_and_system_prompt_file(record: Callable[[], dict[str, Any]]) -> None:
    result = await make_runner().run(call(json_schema=SCHEMA, effort="low"))

    assert result.exit_code == 0
    seen = record()
    argv: list[str] = seen["argv"]
    assert argv[0] == "-p"
    for flag, value in [
        ("--output-format", "json"),
        ("--tools", ""),
        ("--permission-prompts", "none"),
        ("--model", "haiku"),
        ("--effort", "low"),
        ("--json-schema", SCHEMA),
    ]:
        assert argv[argv.index(flag) + 1] == value
    for flag in ("--safe-mode", "--strict-mcp-config", "--no-session-persistence"):
        assert flag in argv
    # S3: the system prompt goes through a file, the messages through stdin (UTF-8 intact).
    assert "--system-prompt" not in argv
    assert seen["system"] == "You are a math tutor. ő ≈ π"
    assert seen["stdin"] == "What is 2 + 2? ∑ ő"
    assert "What is 2 + 2?" not in " ".join(argv)


async def test_optional_flags_absent(record: Callable[[], dict[str, Any]]) -> None:
    await make_runner().run(call())
    argv = record()["argv"]
    assert "--effort" not in argv
    assert "--json-schema" not in argv


async def test_empty_working_directory_is_removed(record: Callable[[], dict[str, Any]]) -> None:
    await make_runner().run(call())
    seen = record()
    assert seen["cwd_contents"] == []  # S2: nothing for the model to find
    assert not Path(seen["cwd"]).exists()
    assert not Path(seen["system_file"]).exists()


async def test_anthropic_api_key_is_removed(
    monkeypatch: pytest.MonkeyPatch, record: Callable[[], dict[str, Any]]
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-should-not-be-used")
    await make_runner().run(call())
    assert record()["anthropic_api_key_set"] is False


async def test_anthropic_api_key_kept_when_allowed(
    monkeypatch: pytest.MonkeyPatch, record: Callable[[], dict[str, Any]]
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-allowed")
    await make_runner(allow_api_key=True).run(call())
    assert record()["anthropic_api_key_set"] is True


async def test_timeout_kills_the_process_tree(
    script: Callable[..., None], record: Callable[[], dict[str, Any]]
) -> None:
    script(sleep=60, spawn_child=True)
    with pytest.raises(CliTimeout):
        await make_runner(timeout_s=3).run(call())
    seen = record()
    assert wait_gone(seen["pid"])
    assert wait_gone(seen["child_pid"])


async def test_cancellation_kills_the_process_tree(
    script: Callable[..., None], record_path: Path
) -> None:
    script(sleep=60, spawn_child=True)
    task = asyncio.create_task(make_runner().run(call()))
    for _ in range(200):  # wait until the fake CLI has started its child
        if record_path.exists():
            break
        await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    seen = json.loads(record_path.read_text(encoding="utf-8"))
    assert wait_gone(seen["pid"])
    assert wait_gone(seen["child_pid"])


async def test_missing_executable_is_a_start_error() -> None:
    runner = CliRunner(["claude-does-not-exist-4711"], timeout_s=5, allow_api_key=False)
    with pytest.raises(CliStartError):
        await runner.run(call())


async def test_version() -> None:
    assert await make_runner().version() == "2.1.337"


# --- S4: native executable only ---------------------------------------------------------------


@pytest.mark.parametrize("name", ["claude.cmd", "claude.CMD", "claude.bat"])
def test_wrapper_scripts_are_refused(tmp_path: Path, name: str) -> None:
    wrapper = tmp_path / name
    wrapper.write_text("@echo off\n", encoding="utf-8")
    with pytest.raises(CliStartError, match="native"):
        resolve_executable(str(wrapper))


def test_missing_configured_path_is_refused(tmp_path: Path) -> None:
    with pytest.raises(CliStartError, match="does not exist"):
        resolve_executable(str(tmp_path / "claude.exe"))


def test_native_executable_is_accepted(tmp_path: Path) -> None:
    exe = tmp_path / "claude.exe"
    exe.write_bytes(b"MZ")
    assert resolve_executable(str(exe)) == str(exe)


# --- cli_output: the pinned fields (§3, §8) ---------------------------------------------------

CLI_JSON = {
    "type": "result",
    "subtype": "success",
    "is_error": False,
    "result": "",
    "structured_output": {"answer": 4},
    "num_turns": 2,
    "stop_reason": "tool_use",
    "usage": {
        "input_tokens": 2,
        "output_tokens": 52,
        "cache_creation_input_tokens": 1473,
        "cache_read_input_tokens": 0,
    },
    "modelUsage": {"claude-haiku-5-5": {}},
    "total_cost_usd": 0.004,
    "some_new_field": "ignored",
}


def test_parse_pinned_fields() -> None:
    result = parse_cli_output(json.dumps(CLI_JSON))
    assert result.structured_output == {"answer": 4}
    assert result.usage.prompt_tokens == 2 + 1473 + 0
    assert result.usage.output_tokens == 52
    assert result.resolved_model("haiku") == "claude-haiku-5-5"
    assert result.api_error_status is None


def test_resolved_model_falls_back_to_the_alias() -> None:
    two = {**CLI_JSON, "modelUsage": {"a": {}, "b": {}}}
    assert parse_cli_output(json.dumps(two)).resolved_model("haiku") == "haiku"
    assert parse_cli_output(json.dumps({**CLI_JSON, "modelUsage": {}})).resolved_model("x") == "x"


def test_stray_line_before_the_json_is_tolerated() -> None:
    text = "Warning: something\n" + json.dumps(CLI_JSON)
    assert parse_cli_output(text).subtype == "success"


@pytest.mark.parametrize(
    "stdout",
    ["", "Please run /login", "[1, 2]", json.dumps({"type": "assistant"})],
)
def test_not_a_result_is_an_output_error(stdout: str) -> None:
    with pytest.raises(CliOutputError):
        parse_cli_output(stdout)

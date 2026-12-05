"""CLI contract test (llm-shim.md §8): the REAL Claude CLI, one call with --json-schema on haiku.

Uses the developer's subscription. Run by hand only, after every CLI update:

    uv run pytest -m contract

It asserts that the fields the shim reads exist with the right types, then runs the shim's own
parser and error mapping on the same output. The CLI implements --json-schema as an internal tool
call (observed: num_turns 2, stop_reason "tool_use"), so don't assert a single turn.

When a usage-limit or logged-out answer happens for real, save its JSON in tests/fixtures/ and
replace the stand-in texts in test_errors.py / errors.USAGE_LIMIT_PATTERN with it.
"""

import json
import os

import pytest

from shim.cli import CliCall, CliRunner, resolve_executable
from shim.errors import interpret

pytestmark = pytest.mark.contract

SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "integer"}},
    "required": ["answer"],
    "additionalProperties": False,
}


async def test_cli_json_output_has_the_pinned_fields() -> None:
    runner = CliRunner(
        [resolve_executable(os.environ.get("SHIM_CLAUDE_PATH"))],
        timeout_s=180,
        allow_api_key=False,
    )
    proc = await runner.run(
        CliCall(
            model="haiku",
            system_prompt="You answer arithmetic questions.",
            stdin_text="What is 2 + 2?",
            json_schema=json.dumps(SCHEMA, separators=(",", ":")),
            effort="low",
        )
    )
    assert proc.exit_code == 0, proc.stderr

    data = json.loads(proc.stdout)
    assert data["type"] == "result"
    assert isinstance(data["subtype"], str)
    assert data["is_error"] is False
    assert isinstance(data["result"], str)
    assert data["structured_output"] == {"answer": 4}
    for field in (
        "input_tokens",
        "output_tokens",
        "cache_creation_input_tokens",
        "cache_read_input_tokens",
    ):
        assert isinstance(data["usage"][field], int), field
    assert isinstance(data["modelUsage"], dict)
    assert len(data["modelUsage"]) >= 1
    assert "api_error_status" in data
    assert data["api_error_status"] is None or isinstance(data["api_error_status"], int)

    # The shim's own reading of the same output.
    result = interpret(proc, structured=True)
    assert result.structured_output == {"answer": 4}
    assert result.resolved_model("haiku").startswith("claude-")

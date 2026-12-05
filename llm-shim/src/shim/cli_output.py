"""Parse the CLI JSON into a typed CliResult with the pinned fields (docs/llm-shim.md §3, §8).

Only the fields the shim reads are modelled; everything else is ignored, so new CLI fields
don't break the shim. The contract test (tests/test_contract.py) keeps these fields true.
"""

import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class CliOutputError(Exception):
    """stdout was not the CLI's JSON result (e.g. a login prompt, or a crash)."""


class CliUsage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0

    @property
    def prompt_tokens(self) -> int:
        # OpenAI's prompt_tokens includes cached tokens; the CLI reports them separately (§3).
        return self.input_tokens + self.cache_creation_input_tokens + self.cache_read_input_tokens


class CliResult(BaseModel):
    """The pinned fields of `claude -p --output-format json` (llm-shim.md §8)."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    type: str
    subtype: str | None = None
    is_error: bool = False
    result: str | None = None
    structured_output: Any = None
    usage: CliUsage = Field(default_factory=CliUsage)
    model_usage: dict[str, Any] = Field(default_factory=dict, alias="modelUsage")
    api_error_status: int | None = None
    total_cost_usd: float | None = None

    def resolved_model(self, requested: str) -> str:
        """The single key of modelUsage, else the requested alias (§3)."""
        if len(self.model_usage) == 1:
            return next(iter(self.model_usage))
        return requested


def _load_json_object(stdout: str) -> dict[str, Any]:
    text = stdout.strip()
    candidates = [text]
    # Tolerate stray lines before the result (warnings): try the last line that looks like JSON.
    candidates += [line for line in reversed(text.splitlines()) if line.lstrip().startswith("{")]
    for candidate in candidates:
        try:
            value = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    raise CliOutputError("the CLI output is not a JSON object")


def parse_cli_output(stdout: str) -> CliResult:
    data = _load_json_object(stdout)
    if data.get("type") != "result":
        raise CliOutputError(f"unexpected CLI output type: {data.get('type')!r}")
    try:
        return CliResult.model_validate(data)
    except ValidationError as exc:
        raise CliOutputError(f"the CLI output has unexpected fields: {exc}") from None

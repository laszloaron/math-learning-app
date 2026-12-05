"""CliResult / exceptions -> OpenAI-shaped error responses (docs/llm-shim.md §5, S8).

The status codes are chosen so the backend's real error paths run (architecture.md §5, LLM
status): 401 -> key_invalid, 429 + insufficient_quota -> quota_exceeded (never retried),
429 otherwise -> retried, 5xx -> retried then provider_unreachable / failed.

Body format, always: {"error": {"type", "message", "code", "param"}}.
"""

import re
from dataclasses import dataclass

from fastapi.responses import JSONResponse

from shim.cli import CliProcessResult
from shim.cli_output import CliOutputError, CliResult, parse_cli_output

LOGIN_MESSAGE = "Claude CLI is not logged in: run `claude` and log in"

# Text of a reached subscription usage limit. The exact wording is not pinned yet: record it
# in tests/test_contract.py's fixtures the first time it happens (llm-shim.md §8).
USAGE_LIMIT_PATTERN = re.compile(
    r"usage limit|limit reached|limit will reset|reached your .*limit|out of (extra )?usage",
    re.IGNORECASE,
)
# Non-JSON output that means "not logged in" (e.g. the CLI printed a login prompt).
LOGIN_PATTERN = re.compile(
    r"not logged in|log ?in|/login|authenticat|oauth|credentials", re.IGNORECASE
)


@dataclass(eq=False)
class ShimError(Exception):
    status: int
    type: str
    code: str | None
    message: str
    param: str | None = None

    def __post_init__(self) -> None:
        super().__init__(self.message)

    @property
    def kind(self) -> str:
        """Short name for the log line (§6: error kind only, never payloads)."""
        return self.code or self.type

    def to_response(self) -> JSONResponse:
        return JSONResponse(
            status_code=self.status,
            content={
                "error": {
                    "type": self.type,
                    "message": self.message,
                    "code": self.code,
                    "param": self.param,
                }
            },
        )


# --- constructors, one per row of §5 -------------------------------------------------------


def invalid_api_key(message: str = "Incorrect API key provided") -> ShimError:
    return ShimError(401, "invalid_request_error", "invalid_api_key", message)


def forbidden(message: str) -> ShimError:
    return ShimError(403, "invalid_request_error", "forbidden", message)


def not_logged_in() -> ShimError:
    return invalid_api_key(LOGIN_MESSAGE)


def insufficient_quota(detail: str) -> ShimError:
    return ShimError(
        429, "insufficient_quota", "insufficient_quota", f"Subscription usage limit: {detail}"
    )


def rate_limited(message: str) -> ShimError:
    return ShimError(429, "requests", "rate_limit_exceeded", message)


def overloaded(message: str) -> ShimError:
    return ShimError(503, "server_error", "overloaded", message)


def timeout(message: str) -> ShimError:
    return ShimError(504, "server_error", "timeout", message)


def server_error(message: str, code: str | None = None) -> ShimError:
    return ShimError(500, "server_error", code, message)


def bad_request(message: str, code: str | None = None, param: str | None = None) -> ShimError:
    return ShimError(400, "invalid_request_error", code, message, param)


def model_not_found(model: str) -> ShimError:
    return ShimError(
        404,
        "invalid_request_error",
        "model_not_found",
        f"The model `{model}` does not exist or is not offered by the dev shim",
        "model",
    )


# --- mapping the CLI's answer -----------------------------------------------------------------


def _short(text: str, limit: int = 300) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + "…"


def _from_api_error(result: CliResult) -> ShimError:
    status = result.api_error_status
    detail = _short(result.result or result.subtype or "")
    if status in (401, 403):
        return not_logged_in()
    if status == 429:
        if USAGE_LIMIT_PATTERN.search(result.result or ""):
            return insufficient_quota(detail)
        return rate_limited(f"Anthropic rate limit: {detail}")
    if status == 529:
        return overloaded(f"Anthropic is overloaded: {detail}")
    if status is not None and status >= 500:
        return overloaded(f"Anthropic server error {status}: {detail}")
    # A usage limit can also arrive without a status.
    if USAGE_LIMIT_PATTERN.search(result.result or ""):
        return insufficient_quota(detail)
    return server_error(f"Claude CLI error ({result.subtype}): {detail}", code=result.subtype)


def interpret(proc: CliProcessResult, *, structured: bool) -> CliResult:
    """Parse the CLI's answer, or raise the ShimError of §5 for it."""
    try:
        result = parse_cli_output(proc.stdout)
    except CliOutputError as exc:
        text = f"{proc.stdout}\n{proc.stderr}"
        if LOGIN_PATTERN.search(text):
            raise not_logged_in() from None
        raise server_error(
            f"Claude CLI failed (exit code {proc.exit_code}): {exc}; {_short(proc.stderr)}"
        ) from None

    if result.is_error or result.api_error_status is not None:
        raise _from_api_error(result)
    if proc.exit_code != 0:
        raise server_error(f"Claude CLI exited with code {proc.exit_code}", code=result.subtype)
    if result.result is None and not (structured and result.structured_output is not None):
        raise server_error("Claude CLI returned no result", code=result.subtype)
    return result

"""Request/response models of the OpenAI subset (docs/llm-shim.md §3).

Requests use `extra="ignore"`, so new SDK fields don't break the shim. Fields the shim
can't honour are accepted by the model and refused by `validate_request` with a named
`400 unsupported_parameter`: failing loudly beats silently returning something else.
"""

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from shim.errors import bad_request, model_not_found

MAX_SCHEMA_CHARS = 24_000  # the only large argument on the command line (§4)

# §3: reasoning_effort -> --effort
EFFORT_MAP = {"minimal": "low", "low": "low", "medium": "medium", "high": "high"}


class ContentPart(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: str
    text: str | None = None


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    role: str
    content: str | list[ContentPart] | None = None


class JsonSchemaFormat(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    name: str | None = None
    schema_: dict[str, Any] = Field(alias="schema")
    strict: bool | None = None  # ignored: the CLI validates anyway


class ResponseFormat(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: str
    json_schema: JsonSchemaFormat | None = None


class ChatCompletionRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    model: str
    messages: list[ChatMessage]
    response_format: ResponseFormat | None = None
    reasoning_effort: str | None = None
    # Accepted and refused if used (validate_request).
    stream: bool | None = None
    n: int | None = None
    tools: Any = None
    tool_choice: Any = None
    functions: Any = None
    function_call: Any = None
    logprobs: bool | None = None
    top_logprobs: int | None = None
    # temperature, top_p, max_tokens, max_completion_tokens, seed, user, metadata: ignored (S6).


class ValidatedRequest(BaseModel):
    """What the endpoint needs after validation."""

    model: str
    messages: list[tuple[Literal["system", "user", "assistant"], str]]
    json_schema: str | None
    effort: str | None


def _message_text(message: ChatMessage, index: int) -> str:
    content = message.content
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    texts: list[str] = []
    for part in content:
        if part.type == "image_url":
            raise bad_request(
                "image input is not supported by the dev shim",
                code="unsupported_content",
                param=f"messages[{index}].content",
            )
        if part.type != "text" or part.text is None:
            raise bad_request(
                f"content part type `{part.type}` is not supported by the dev shim",
                code="unsupported_content",
                param=f"messages[{index}].content",
            )
        texts.append(part.text)
    return "\n".join(texts)


def _refuse_unsupported(req: ChatCompletionRequest) -> None:
    used: list[str] = []
    if req.stream:
        used.append("stream")
    if req.n is not None and req.n > 1:
        used.append("n")
    for name in ("tools", "tool_choice", "functions", "function_call"):
        if getattr(req, name) not in (None, [], {}):
            used.append(name)
    if req.logprobs:
        used.append("logprobs")
    if req.top_logprobs:
        used.append("top_logprobs")
    if used:
        raise bad_request(
            f"`{used[0]}` is not supported by the dev shim",
            code="unsupported_parameter",
            param=used[0],
        )


def _schema_argument(fmt: ResponseFormat | None) -> str | None:
    if fmt is None or fmt.type == "text":
        return None
    if fmt.type == "json_schema":
        if fmt.json_schema is None:
            raise bad_request("response_format.json_schema is missing", param="response_format")
        text = json.dumps(fmt.json_schema.schema_, separators=(",", ":"), ensure_ascii=False)
        if len(text) > MAX_SCHEMA_CHARS:
            raise bad_request(
                f"the JSON schema is longer than {MAX_SCHEMA_CHARS} characters",
                param="response_format",
            )
        return text
    raise bad_request(
        f"response_format type `{fmt.type}` is not supported by the dev shim",
        code="unsupported_parameter",
        param="response_format",
    )


def validate_request(req: ChatCompletionRequest, models: list[str]) -> ValidatedRequest:
    """Apply the rules of §3, raising the matching ShimError."""
    if req.model not in models:
        raise model_not_found(req.model)
    _refuse_unsupported(req)

    messages: list[tuple[Literal["system", "user", "assistant"], str]] = []
    for index, message in enumerate(req.messages):
        role = "system" if message.role == "developer" else message.role
        if role not in ("system", "user", "assistant"):
            raise bad_request(
                f"message role `{message.role}` is not supported by the dev shim",
                code="unsupported_parameter",
                param=f"messages[{index}].role",
            )
        messages.append((role, _message_text(message, index)))  # pyright: ignore[reportArgumentType]

    if not any(role == "user" for role, _ in messages):
        raise bad_request("at least one `user` message is required", param="messages")
    if messages[-1][0] != "user":
        raise bad_request("the last message must be a `user` message", param="messages")

    effort: str | None = None
    if req.reasoning_effort is not None:
        effort = EFFORT_MAP.get(req.reasoning_effort)
        if effort is None:
            raise bad_request(
                f"reasoning_effort `{req.reasoning_effort}` is not supported by the dev shim",
                param="reasoning_effort",
            )

    return ValidatedRequest(
        model=req.model,
        messages=messages,
        json_schema=_schema_argument(req.response_format),
        effort=effort,
    )


# --- responses ---------------------------------------------------------------------------------


class ResponseMessage(BaseModel):
    role: Literal["assistant"] = "assistant"
    content: str
    refusal: None = None


class Choice(BaseModel):
    index: int = 0
    finish_reason: Literal["stop"] = "stop"  # "length" never happens in dev (S6)
    message: ResponseMessage


class PromptTokensDetails(BaseModel):
    cached_tokens: int


class Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    prompt_tokens_details: PromptTokensDetails


class ChatCompletion(BaseModel):
    id: str
    object: Literal["chat.completion"] = "chat.completion"
    created: int
    model: str
    choices: list[Choice]
    usage: Usage


class ModelEntry(BaseModel):
    id: str
    object: Literal["model"] = "model"
    created: int = 0
    owned_by: str = "anthropic"


class ModelList(BaseModel):
    object: Literal["list"] = "list"
    data: list[ModelEntry]


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    cli_version: str
    in_flight: int
    queued: int

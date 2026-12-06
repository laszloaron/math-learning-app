"""One error body for the whole API (docs/backend.md §6.7, architecture.md §6):
`{"error": {"kind", "message"}}`, plus `question` and `suggestions` for `needs_clarification`.

- `DomainError` → its own status (404/409/422/401/429);
- `LLMError` → 503 with the learner hint (`LLMNoKey` 409);
- a request that doesn't match its schema → 422, kind `invalid_request`.
"""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.domain.errors import DomainError, NeedsClarification
from app.llm.errors import LLMError


class ErrorDetail(BaseModel):
    kind: str
    message: str
    question: str | None = None
    suggestions: list[str] | None = None


class ErrorBody(BaseModel):
    error: ErrorDetail


def error_response(status: int, kind: str, message: str, **extra: Any) -> JSONResponse:
    detail = ErrorDetail(kind=kind, message=message, **extra)
    return JSONResponse(
        status_code=status,
        content=ErrorBody(error=detail).model_dump(exclude_none=True),
    )


async def _domain(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DomainError)
    if isinstance(exc, NeedsClarification):
        return error_response(
            exc.status_code,
            exc.kind,
            exc.message,
            question=exc.question,
            suggestions=exc.suggestions,
        )
    return error_response(exc.status_code, exc.kind, exc.message)


async def _llm(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, LLMError)
    return error_response(exc.status_code, exc.kind, exc.message)


async def _validation(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    errors = exc.errors()
    message = "The request is not valid."
    if errors:
        first = errors[0]
        where = ".".join(str(p) for p in first.get("loc", ()) if p != "body")
        message = f"{where}: {first.get('msg', 'invalid')}" if where else str(first.get("msg"))
    # Never echo the input back: it may hold a password or an API key (B13).
    return error_response(422, "invalid_request", message)


def install(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, _domain)
    app.add_exception_handler(LLMError, _llm)
    app.add_exception_handler(RequestValidationError, _validation)


# For the OpenAPI schema: the error responses every route can give.
ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorBody} for code in (401, 404, 409, 422, 429, 503)
}

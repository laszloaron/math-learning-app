"""The shim's FastAPI app and `uv run shim` (docs/llm-shim.md §3, §6, §7).

Endpoints: POST /v1/chat/completions, GET /v1/models, GET /health. Every request passes the
protection middleware (Host allowlist, no Origin, bearer key) before anything else.
"""

import asyncio
import contextlib
import hmac
import ipaddress
import json
import logging
import os
import sys
import time
import uuid
from collections.abc import Awaitable, Mapping

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Receive, Scope, Send

from shim import errors
from shim.cli import (
    CallLimiter,
    CliCall,
    CliProcessResult,
    CliRunner,
    CliStartError,
    CliTimeout,
    ShimBusy,
    resolve_executable,
)
from shim.cli_output import CliResult
from shim.errors import ShimError
from shim.schemas import (
    ChatCompletion,
    ChatCompletionRequest,
    Choice,
    Health,
    ModelEntry,
    ModelList,
    PromptTokensDetails,
    ResponseMessage,
    Usage,
    validate_request,
)
from shim.settings import ShimSettings
from shim.transcript import build_prompt

log = logging.getLogger("llm_shim")

DISCONNECT_POLL_S = 0.5
CLIENT_CLOSED_REQUEST = 499  # nginx's code; nobody reads it, the client is gone


class ClientDisconnected(Exception):
    pass


# --- protection (§6) ---------------------------------------------------------------------------


def allowed_hosts(settings: ShimSettings) -> frozenset[str]:
    port = settings.port
    names = {"127.0.0.1", "localhost", "host.docker.internal", settings.host}
    return frozenset(f"{name}:{port}".lower() for name in names)


def check_headers(
    headers: Mapping[str, str], *, api_key: str, hosts: frozenset[str]
) -> ShimError | None:
    """Host allowlist (DNS rebinding), no Origin (browsers), bearer key (constant time)."""
    if headers.get("host", "").lower() not in hosts:
        return errors.forbidden("Host not allowed")
    if "origin" in headers:
        return errors.forbidden("requests from a browser are not allowed")
    scheme, _, token = headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(
        token.strip().encode("utf-8"), api_key.encode("utf-8")
    ):
        return errors.invalid_api_key()
    return None


class ProtectionMiddleware:
    """Pure ASGI, so it runs before routing and validation and covers every path."""

    def __init__(self, app: ASGIApp, *, api_key: str, hosts: frozenset[str]) -> None:
        self.app = app
        self.api_key = api_key
        self.hosts = hosts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers = {
                key.decode("latin-1").lower(): value.decode("latin-1")
                for key, value in scope["headers"]
            }
            problem = check_headers(headers, api_key=self.api_key, hosts=self.hosts)
            if problem is not None:
                log.warning("refused %s %s: %s", scope["method"], scope["path"], problem.kind)
                await problem.to_response()(scope, receive, send)
                return
        await self.app(scope, receive, send)


# --- one call ----------------------------------------------------------------------------------


async def run_unless_disconnected[T](request: Request, work: Awaitable[T], poll_s: float) -> T:
    """FastAPI doesn't cancel a handler when the client goes away (§4 step 4): watch for it
    and cancel the work, which kills the CLI's process tree."""
    task = asyncio.ensure_future(work)
    try:
        while True:
            done, _ = await asyncio.wait({task}, timeout=poll_s)
            if done:
                return task.result()
            if await request.is_disconnected():
                raise ClientDisconnected
    finally:
        if not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task


def build_completion(result: CliResult, model: str, structured: bool) -> ChatCompletion:
    if structured and result.structured_output is not None:
        content = json.dumps(result.structured_output, ensure_ascii=False)  # S5
    else:
        content = result.result or ""
    usage = result.usage
    return ChatCompletion(
        id=f"chatcmpl-shim-{uuid.uuid4().hex}",
        created=int(time.time()),
        model=result.resolved_model(model),
        choices=[Choice(message=ResponseMessage(content=content))],
        usage=Usage(
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.output_tokens,
            total_tokens=usage.prompt_tokens + usage.output_tokens,
            prompt_tokens_details=PromptTokensDetails(cached_tokens=usage.cache_read_input_tokens),
        ),
    )


# --- app ---------------------------------------------------------------------------------------


def create_app(
    settings: ShimSettings,
    runner: CliRunner,
    cli_version: str,
    *,
    disconnect_poll_s: float = DISCONNECT_POLL_S,
) -> FastAPI:
    app = FastAPI(
        title="llm-shim (dev only)",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    limiter = CallLimiter(settings.max_concurrency, settings.queue_timeout_s)
    app.add_middleware(
        ProtectionMiddleware,
        api_key=settings.api_key.get_secret_value(),
        hosts=allowed_hosts(settings),
    )

    @app.exception_handler(ShimError)
    async def _shim_error(_: Request, exc: ShimError) -> Response:
        return exc.to_response()

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> Response:
        first = exc.errors()[0] if exc.errors() else {}
        loc = ".".join(str(p) for p in first.get("loc", ()) if p != "body")
        message = f"invalid request: {loc or 'body'}: {first.get('msg', 'invalid')}"
        return errors.bad_request(message, param=loc or None).to_response()

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> Response:
        return errors.ShimError(
            exc.status_code, "invalid_request_error", None, str(exc.detail)
        ).to_response()

    @app.post("/v1/chat/completions")
    async def chat_completions(body: ChatCompletionRequest, request: Request) -> Response:
        started = time.monotonic()
        valid = validate_request(body, settings.models)  # raises ShimError (400/404)
        prompt = build_prompt(valid.messages)
        call = CliCall(
            model=valid.model,
            system_prompt=prompt.system,
            stdin_text=prompt.stdin,
            json_schema=valid.json_schema,
            effort=valid.effort,
        )
        structured = valid.json_schema is not None

        async def limited_call() -> CliProcessResult:
            async with limiter.slot():
                return await runner.run(call)

        exit_code: int | None = None
        try:
            proc = await run_unless_disconnected(request, limited_call(), disconnect_poll_s)
            exit_code = proc.exit_code
            result = errors.interpret(proc, structured=structured)
        except ClientDisconnected:
            _log_call(valid.model, started, CLIENT_CLOSED_REQUEST, "client_disconnected")
            return Response(status_code=CLIENT_CLOSED_REQUEST)
        except ShimBusy as exc:
            error: ShimError = errors.rate_limited(str(exc))
        except CliTimeout as exc:
            error = errors.timeout(str(exc))
        except CliStartError as exc:
            error = errors.server_error(str(exc), code="cli_missing")
        except ShimError as exc:
            error = exc
        else:
            completion = build_completion(result, valid.model, structured)
            _log_call(
                valid.model, started, 200, None, exit_code, completion.usage, result.total_cost_usd
            )
            if settings.log_payloads:
                log.info(
                    "payload system=%r stdin=%r reply=%r",
                    prompt.system,
                    prompt.stdin,
                    completion.choices[0].message.content,
                )
            return JSONResponse(completion.model_dump())
        _log_call(valid.model, started, error.status, error.kind, exit_code)
        return error.to_response()

    @app.get("/v1/models")
    async def list_models() -> ModelList:
        # Static: the CLI has no "list models" command (§3).
        return ModelList(data=[ModelEntry(id=m) for m in settings.models])

    @app.get("/health")
    async def health() -> Health:
        return Health(cli_version=cli_version, in_flight=limiter.in_flight, queued=limiter.queued)

    return app


def _log_call(
    model: str,
    started: float,
    status: int,
    error_kind: str | None,
    exit_code: int | None = None,
    usage: Usage | None = None,
    cost_usd: float | None = None,
) -> None:
    """§6: method, model, duration, tokens, exit code and error kind only."""
    log.info(
        "chat model=%s status=%s error=%s duration=%.1fs exit=%s prompt_tokens=%s "
        "completion_tokens=%s list_price_usd=%s",
        model,
        status,
        error_kind or "-",
        time.monotonic() - started,
        exit_code if exit_code is not None else "-",
        usage.prompt_tokens if usage else "-",
        usage.completion_tokens if usage else "-",
        f"{cost_usd:.4f}" if cost_usd is not None else "-",
    )


# --- `uv run shim` -----------------------------------------------------------------------------


def load_settings() -> ShimSettings:
    try:
        return ShimSettings()  # pyright: ignore[reportCallIssue]  # values come from env
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(map(str, e['loc'])) or 'settings'}: {e['msg']}" for e in exc.errors()
        )
        raise SystemExit(f"llm-shim refuses to start: {problems}") from None


def host_warning(host: str) -> str | None:
    """§7: warn loudly if the host is not loopback or a private bridge address."""
    if host == "localhost":
        return None
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return f"SHIM_HOST={host} is not an IP address; use 127.0.0.1 (llm-shim.md §6)"
    if address.is_unspecified:
        return f"SHIM_HOST={host} listens on every interface; never do this (llm-shim.md §6)"
    if address.is_loopback or address.is_private:
        return None
    return f"SHIM_HOST={host} is a public address; other machines may reach the shim"


def startup_checks(settings: ShimSettings) -> tuple[CliRunner, str]:
    """§7: the native executable exists, `claude --version` runs; the key was validated by
    the settings. Any failure stops the shim with a clear message."""
    try:
        path = resolve_executable(settings.claude_path)
        runner = CliRunner(
            [path], timeout_s=settings.timeout_s, allow_api_key=settings.allow_api_key
        )
        version = asyncio.run(asyncio.wait_for(runner.version(), timeout=30))
    except CliStartError as exc:
        raise SystemExit(f"llm-shim refuses to start: {exc}") from None
    except TimeoutError:
        raise SystemExit("llm-shim refuses to start: `claude --version` timed out") from None
    log.info("Claude CLI %s at %s", version, path)
    if (warning := host_warning(settings.host)) is not None:
        log.warning("WARNING: %s", warning)
    if os.environ.get("ANTHROPIC_API_KEY"):
        if settings.allow_api_key:
            log.warning("WARNING: ANTHROPIC_API_KEY is passed to the CLI: calls are billed to it")
        else:
            log.info("ANTHROPIC_API_KEY is removed from the CLI's environment (S7)")
    if settings.log_payloads:
        log.warning("SHIM_LOG_PAYLOADS=true: prompts and answers are logged")
    return runner, version


def run() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s: %(message)s")
    settings = load_settings()
    runner, version = startup_checks(settings)
    app = create_app(settings, runner, version)
    print(f"llm-shim listening on http://{settings.host}:{settings.port}", file=sys.stderr)
    # No --reload: on Windows it switches uvicorn to a loop without subprocess support.
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="info")

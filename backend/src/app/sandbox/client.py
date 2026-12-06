"""`SandboxClient` (docs/sandbox.md §3, §10).

- One `httpx.AsyncClient`; per-endpoint timeouts slightly above the sandbox's own limits
  **plus the sandbox's queue wait** (sandbox `queues.py`: render 600 s, python 30 s, latex 60 s,
  assemble 120 s), because a request first waits for a slot there.
- Retries `503` (busy; honours `Retry-After`), other `5xx` and connection errors, with backoff,
  up to 3 times. `200 ok:false` is a result, never retried here: the pipeline decides (V4).
- Cancelling the job cancels the awaiting coroutine, which drops the HTTP request; the sandbox
  then kills the child process (sandbox.md X2).

The response models are the backend's own copy of the sandbox's (architecture.md §8: no shared
code).
"""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any, Literal, Protocol

import httpx
from pydantic import BaseModel, Field

from app.domain.errors import JobFailed

log = logging.getLogger(__name__)

# Sandbox limit + its queue wait + a margin (sandbox.md §10).
TIMEOUT_PYTHON_S = 15 + 30
TIMEOUT_LATEX_S = 40 + 60
TIMEOUT_DRAFT_S = 150 + 600
TIMEOUT_FINAL_S = 330 + 600
TIMEOUT_ASSEMBLE_S = 120 + 120
RETRIES = 3
BACKOFF_S = (2.0, 5.0, 12.0)
MAX_RETRY_AFTER_S = 60.0

Sleep = Callable[[float], Awaitable[None]]


class SandboxUnavailable(JobFailed):
    """The sandbox could not be reached or kept failing; the job fails with this message."""

    def __init__(
        self, message: str = "The code runner is not available right now. Try again."
    ) -> None:
        super().__init__("sandbox_unavailable", message)


# --- response models (sandbox.md §3) ----------------------------------------------------------


class PythonError(BaseModel):
    kind: str
    message: str
    line: int | None = None


class PythonResult(BaseModel):
    ok: bool
    value: float | None = None
    error: PythonError | None = None
    duration_ms: int | None = None


class LatexResult(BaseModel):
    ok: bool
    error: str | None = None


class SceneError(BaseModel):
    kind: str
    step: int | None = None
    ids: list[str] = Field(default_factory=list)
    message: str
    line: int | None = None
    traceback: str | None = None


class RenderResult(BaseModel):
    ok: bool
    video_b64: str | None = None
    srt: str | None = None
    duration_s: float | None = None
    width: int | None = None
    height: int | None = None
    step_end_times: list[float] | None = None
    render_ms: int | None = None
    error: SceneError | None = None


class AssembleResult(BaseModel):
    ok: bool
    video_b64: str | None = None
    srt: str | None = None
    duration_s: float | None = None
    error: str | None = None


class LessonApi(BaseModel):
    lesson_version: str
    manim_version: str
    api_doc: str


class SceneFile(BaseModel):
    video: bytes
    srt: str | None = None


Quality = Literal["draft", "final"]


class SandboxClient(Protocol):
    async def run_python(self, code: str, timeout_s: float = 10) -> PythonResult: ...

    async def check_latex(self, formulas: list[str]) -> list[LatexResult]: ...

    async def render_scene(
        self, code: str, storyboard: dict[str, Any], quality: Quality, seed: int
    ) -> RenderResult: ...

    async def assemble(self, scenes: list[SceneFile]) -> AssembleResult: ...

    async def lesson_api(self) -> LessonApi: ...

    async def health(self) -> bool: ...


class HttpSandboxClient:
    def __init__(
        self,
        base_url: str,
        *,
        client: httpx.AsyncClient | None = None,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._client = client or httpx.AsyncClient(base_url=base_url)
        self._sleep = sleep

    async def close(self) -> None:
        await self._client.aclose()

    async def run_python(self, code: str, timeout_s: float = 10) -> PythonResult:
        data = await self._post(
            "/python/run", TIMEOUT_PYTHON_S, json={"code": code, "timeout_s": timeout_s}
        )
        return PythonResult.model_validate(data)

    async def check_latex(self, formulas: list[str]) -> list[LatexResult]:
        if not formulas:
            return []
        data = await self._post("/manim/render-latex", TIMEOUT_LATEX_S, json={"formulas": formulas})
        return [LatexResult.model_validate(r) for r in data.get("results", [])]

    async def render_scene(
        self, code: str, storyboard: dict[str, Any], quality: Quality, seed: int
    ) -> RenderResult:
        timeout = TIMEOUT_DRAFT_S if quality == "draft" else TIMEOUT_FINAL_S
        body = {"code": code, "storyboard": storyboard, "quality": quality, "seed": seed}
        return RenderResult.model_validate(
            await self._post("/manim/render-scene", timeout, json=body)
        )

    async def assemble(self, scenes: list[SceneFile]) -> AssembleResult:
        files: list[tuple[str, tuple[str, bytes, str]]] = []
        manifest: list[dict[str, str | None]] = []
        for i, scene in enumerate(scenes):
            video_name = f"scene_{i}.mp4"
            files.append((video_name, (video_name, scene.video, "video/mp4")))
            srt_name = None
            if scene.srt is not None:
                srt_name = f"scene_{i}.srt"
                files.append((srt_name, (srt_name, scene.srt.encode("utf-8"), "text/plain")))
            manifest.append({"video": video_name, "srt": srt_name})
        data = await self._post(
            "/video/assemble",
            TIMEOUT_ASSEMBLE_S,
            files=files,
            data={"manifest": json.dumps({"scenes": manifest})},
        )
        return AssembleResult.model_validate(data)

    async def lesson_api(self) -> LessonApi:
        response = await self._request("GET", "/lesson/api", 15)
        return LessonApi.model_validate(response.json())

    async def health(self) -> bool:
        try:
            response = await self._client.get("/health", timeout=5)
            return response.status_code == 200
        except httpx.HTTPError:
            return False

    async def _post(self, path: str, limit_s: float, **kwargs: Any) -> dict[str, Any]:
        response = await self._request("POST", path, limit_s, **kwargs)
        data = response.json()
        if not isinstance(data, dict):
            raise SandboxUnavailable("The code runner sent an invalid answer.")
        return data

    async def _request(
        self, method: str, path: str, limit_s: float, **kwargs: Any
    ) -> httpx.Response:
        attempt = 0
        while True:
            wait = BACKOFF_S[min(attempt, len(BACKOFF_S) - 1)]
            try:
                response = await self._client.request(method, path, timeout=limit_s, **kwargs)
            except httpx.TimeoutException:
                # A timeout after the sandbox's own limit + queue wait is not transient.
                raise SandboxUnavailable("The code runner took too long.") from None
            except httpx.TransportError as exc:
                if attempt >= RETRIES:
                    raise SandboxUnavailable() from exc
            else:
                if response.status_code < 500:
                    if response.status_code >= 400:
                        log.error(
                            "sandbox %s %s: %s", path, response.status_code, response.text[:500]
                        )
                        raise SandboxUnavailable("The code runner refused the request.")
                    return response
                if attempt >= RETRIES:
                    raise SandboxUnavailable()
                if response.status_code == 503:
                    wait = _retry_after(response) or wait
            attempt += 1
            await self._sleep(wait)


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("Retry-After")
    try:
        return min(float(value), MAX_RETRY_AFTER_S) if value else None
    except ValueError:
        return None

"""Sandbox API (docs/sandbox.md §3).

Every endpoint that runs code waits for a slot in its kind's queue (X8), then runs one child
process (X2). Generated-code failures are `200 {"ok": false}` (X3); 400 = invalid request,
413 = too large, 503 + Retry-After = the queue wait was exceeded, 500 = a sandbox bug.
When the backend drops the request (job cancelled), the child is killed (X2).
"""

import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from importlib.metadata import PackageNotFoundError, version

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from sandbox import assemble as assembly
from sandbox import latex, manim_runner, python_runner
from sandbox.procs import Disconnected
from sandbox.queues import QueueBusy, make_queues
from sandbox.schemas import (
    AssembleManifest,
    AssembleResponse,
    Health,
    LatexRequest,
    LatexResponse,
    LessonApi,
    PythonRunRequest,
    PythonRunResponse,
    QueueStatus,
    RenderRequest,
    RenderResponse,
)

MAX_ASSEMBLE_FILES = 40
CLIENT_GONE = 499  # nginx's "client closed request"; nobody reads it, the log does


def _manim_version() -> str:
    try:
        return version("manim")
    except PackageNotFoundError:
        return "missing"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    from lesson import api_doc  # imports Manim; built once, so a broken library fails at start

    app.state.lesson_api = LessonApi(
        lesson_version=api_doc.lesson_version(),
        manim_version=_manim_version(),
        api_doc=api_doc.build(),
    )
    yield


app = FastAPI(title="Sandbox", version="0.1.0", lifespan=lifespan)
queues = make_queues()


@app.exception_handler(QueueBusy)
async def queue_busy(_request: Request, exc: QueueBusy) -> Response:
    return JSONResponse(
        status_code=503,
        content={"detail": str(exc)},
        headers={"Retry-After": str(exc.retry_after_s)},
    )


@app.exception_handler(RequestValidationError)
async def invalid_request(_request: Request, exc: RequestValidationError) -> Response:
    """§3: an invalid request (e.g. a storyboard that fails validation) is 400, not 422."""
    errors = [
        {"loc": list(e.get("loc", ())), "msg": str(e.get("msg", ""))} for e in exc.errors()[:20]
    ]
    return JSONResponse(status_code=400, content={"detail": errors})


@app.exception_handler(Disconnected)
async def client_gone(_request: Request, _exc: Disconnected) -> Response:
    return Response(status_code=CLIENT_GONE)


@app.post("/python/run")
async def python_run(body: PythonRunRequest, request: Request) -> PythonRunResponse:
    async with queues["python"].slot():
        return await python_runner.run_python(body, request.is_disconnected)


@app.post("/manim/render-latex")
async def render_latex(body: LatexRequest, request: Request) -> LatexResponse:
    async with queues["latex"].slot():
        return await latex.check_formulas(body, request.is_disconnected)


@app.post("/manim/render-scene")
async def render_scene(body: RenderRequest, request: Request) -> RenderResponse:
    async with queues["render"].slot():
        return await manim_runner.render_scene(body, request.is_disconnected)


@app.post("/video/assemble")
async def video_assemble(request: Request) -> AssembleResponse:
    """Multipart: a `manifest` field (JSON, AssembleManifest) and the files it names."""
    form = await request.form(max_files=MAX_ASSEMBLE_FILES, max_fields=MAX_ASSEMBLE_FILES + 1)
    try:
        raw = form.get("manifest")
        if not isinstance(raw, str):
            raise ValueError("the `manifest` field is missing")
        manifest = AssembleManifest.model_validate(json.loads(raw))
        scenes: list[assembly.ScenePart] = []
        for part in manifest.scenes:
            video = form.get(part.video)
            if video is None or isinstance(video, str):
                raise ValueError(f"the file {part.video!r} is missing")
            if video.size is not None and video.size > assembly.MAX_SCENE_BYTES:
                return JSONResponse(  # type: ignore[return-value]
                    status_code=413, content={"detail": f"{part.video!r} is too large"}
                )
            subtitles = form.get(part.srt) if part.srt else None
            if subtitles is not None and isinstance(subtitles, str):
                srt_text: str | None = subtitles
            elif subtitles is not None:
                srt_text = (await subtitles.read()).decode("utf-8")
            else:
                srt_text = None
            scenes.append(assembly.ScenePart(video=await video.read(), srt=srt_text))
    except (ValueError, ValidationError, UnicodeDecodeError) as exc:
        return JSONResponse(status_code=400, content={"detail": str(exc)[:500]})  # type: ignore[return-value]
    finally:
        await form.close()
    async with queues["assemble"].slot():
        return await assembly.assemble(scenes, request.is_disconnected)


@app.get("/lesson/api")
async def lesson_api(request: Request) -> LessonApi:
    return request.app.state.lesson_api


@app.get("/health")
async def get_health() -> Health:
    return Health(
        status="ok",
        manim_version=_manim_version(),
        queues={kind: QueueStatus(**queue.status()) for kind, queue in queues.items()},
    )

"""/manim/render-scene: render one generated scene and turn the outcome into a result or a V4
error report (docs/sandbox.md §6).

The scene process (LessonScene) writes report.json: the step-end times, or the first failure
(a check, an exception with its trimmed traceback, memory). Without a report (the file failed
before the scene started, or the process was killed) the error comes from the exit status and
the end of stderr.
"""

import asyncio
import base64
import json
import re
import shutil
import sys
import tempfile
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from sandbox import media, procs
from sandbox.schemas import RenderRequest, RenderResponse, SceneError
from sandbox.static_checks import check_scene

QUALITY_FLAG = {"draft": "-ql", "final": "-qm"}  # 480p15 / 720p30 (Manim presets)
TIMEOUT_S = {"draft": 120, "final": 300}
MAX_VIDEO_BYTES = 25 * 1024 * 1024  # a final 720p scene is 1–4 MB (X7)

# The background is render config (X4): a config file passed with -c, not code in the scene.
CONFIG_FILE = """\
[CLI]
background_color = #0D1117
"""

_EXCEPTION_LINE = re.compile(r"^\s*([A-Za-z_][\w.]*(?:Error|Exception|Exit)):\s?(.*)$")
_SCENE_LINE = re.compile(r'scene\.py(?:", line |:)(\d+)')


def limits(quality: str) -> procs.Limits:
    """§6.1 step 4: draft 120 s / final 300 s wall, CPU slightly above, 2 GB, 256 processes."""
    wall = TIMEOUT_S[quality]
    return procs.Limits(
        wall_s=wall,
        cpu_s=wall + 15,
        address_space_mb=2048,
        nproc=256,
        file_size_mb=200,
    )


def command(run_dir: Path, quality: str, seed: int) -> list[str]:
    return [
        sys.executable,
        "-I",
        "-m",
        "manim",
        "render",
        QUALITY_FLAG[quality],
        "--format",
        "mp4",
        "--renderer",
        "cairo",
        "--media_dir",
        str(run_dir / "media"),
        "--seed",
        str(seed),
        "--progress_bar",
        "none",
        "--disable_caching",
        "--verbosity",
        "WARNING",  # keeps stderr short, so the error at its end is never cut off
        "--config_file",
        str(run_dir / "lesson.cfg"),
        str(run_dir / "scene.py"),
        "GeneratedScene",
    ]


def _failure(kind: str, message: str, **fields: Any) -> RenderResponse:
    return RenderResponse(ok=False, error=SceneError(kind=kind, message=message, **fields))  # pyright: ignore[reportArgumentType]


def error_from_stderr(stderr: str) -> SceneError:
    """No report: the last `XxxError: message` line, and the last line number in scene.py."""
    message = "the render failed without an error message"
    for line in reversed(stderr.splitlines()):
        match = _EXCEPTION_LINE.match(line)
        if match:
            message = f"{match.group(1).rsplit('.', 1)[-1]}: {match.group(2)}".strip()
            break
    if "MemoryError" in message:
        return SceneError(kind="memory", message="the render ran out of memory")
    lines = _SCENE_LINE.findall(stderr)
    tail = "\n".join(stderr.strip().splitlines()[-20:])[-2000:] or None
    return SceneError(
        kind="runtime",
        message=message[:2000],
        line=int(lines[-1]) if lines else None,
        traceback=tail,
    )


def _read_report(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    return data if isinstance(data, dict) else None


def outcome(
    result: procs.ProcResult, report: dict[str, Any] | None, quality: str
) -> RenderResponse | None:
    """The failure response, or None when the scene finished and the video can be checked."""
    if result.timed_out or result.cpu_limit_hit:
        return _failure(
            "timeout",
            f"the render did not finish in {TIMEOUT_S[quality]} s; likely a very long run_time, "
            "many updaters or a huge object",
        )
    if report is not None and report.get("ok") is False and isinstance(report.get("error"), dict):
        return RenderResponse(ok=False, error=SceneError.model_validate(report["error"]))
    if result.exit_code != 0 or report is None:
        if result.killed or "MemoryError" in result.stderr:
            return _failure("memory", "the render ran out of memory")
        error = error_from_stderr(result.stderr)
        if report is not None:  # the scene finished; writing the video failed
            error.message = f"the video could not be written: {error.message}"
        return RenderResponse(ok=False, error=error)
    return None


def _find_video(media_dir: Path) -> Path:
    found = sorted(media_dir.glob("videos/**/GeneratedScene.mp4"))
    if len(found) != 1:
        raise media.InvalidVideo(f"expected one GeneratedScene.mp4, found {len(found)}")
    return found[0]


async def render_scene(
    request: RenderRequest, is_disconnected: Callable[[], Awaitable[bool]] | None = None
) -> RenderResponse:
    started = time.monotonic()
    problem = check_scene(request.code, len(request.storyboard.steps))
    if problem is not None:
        return _failure(problem.kind, problem.message, line=problem.line)

    run_dir = Path(tempfile.mkdtemp(prefix="run-", dir=tempfile.gettempdir()))  # mode 700
    try:
        (run_dir / "scene.py").write_text(request.code, encoding="utf-8")
        (run_dir / "storyboard.json").write_text(
            request.storyboard.model_dump_json(), encoding="utf-8"
        )
        (run_dir / "lesson.cfg").write_text(CONFIG_FILE, encoding="utf-8")
        report_path = run_dir / "report.json"
        env = procs.base_env(run_dir) | {
            "LESSON_STORYBOARD": str(run_dir / "storyboard.json"),
            "LESSON_REPORT": str(report_path),
        }
        result = await procs.run_child(
            command(run_dir, request.quality, request.seed),
            cwd=run_dir,
            env=env,
            limits=limits(request.quality),
            is_disconnected=is_disconnected,
        )
        report = _read_report(report_path)
        failed = outcome(result, report, request.quality)
        if failed is not None:
            return failed
        assert report is not None
        step_end_times = [float(t) for t in report.get("step_end_times", [])]
        played = step_end_times[-1] if step_end_times else 0.0
        try:
            video = _find_video(run_dir / "media")
            if video.stat().st_size > MAX_VIDEO_BYTES:
                raise media.InvalidVideo(f"it is {video.stat().st_size // 1024} KB")
            info = await asyncio.to_thread(media.verify, video, request.quality, played)
        except media.InvalidVideo as exc:
            return _failure("runtime", f"rendered video is invalid: {exc}")
        srt_file = video.with_suffix(".srt")
        srt = srt_file.read_text(encoding="utf-8") if srt_file.exists() else ""
        return RenderResponse(
            ok=True,
            video_b64=base64.b64encode(video.read_bytes()).decode("ascii"),
            srt=srt,
            duration_s=info.duration_s,
            width=info.width,
            height=info.height,
            step_end_times=step_end_times,
            frames=[],
            render_ms=int((time.monotonic() - started) * 1000),
        )
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)

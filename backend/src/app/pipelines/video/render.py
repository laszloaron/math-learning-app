"""Steps 4-5, `SceneRenderer`: the render-and-fix loop of one scene (docs/video-pipeline.md
step 4, V4; backend.md §3.3 `code_attempts` / `fix_attempts`).

- V3 writes a code version; it is checked (code checks) and draft-rendered (`-ql`, with the
  per-step checks of the `lesson` library). On failure the error report goes to V4, at most
  3 fixes per code version.
- If they all fail, the code is regenerated once from scratch (V3 with one line per earlier
  error); the storyboard is never regenerated (the next scenes' start states depend on it).
- If the second code version fails too, the scene fails, and with it the video (US-24).
- After a good draft, the final render (`-qm`); its file is saved through the `SceneStore`
  callback at once, so a *Retry* redoes only the failed scenes.
"""

import base64
import hashlib
import logging
from typing import Protocol

from pydantic import BaseModel

from app.llm.types import LLM
from app.pipelines.video.checks import CodeChecker, extract_code
from app.pipelines.video.codegen import SceneCoder
from app.pipelines.video.state import SceneDescription, SceneObject
from app.sandbox.client import RenderResult, SandboxClient, SceneError

log = logging.getLogger(__name__)

MAX_CODE_VERSIONS = 2
MAX_FIXES = 3
TRACEBACK_CHARS = 2500


class SceneWork(BaseModel):
    """What the loop needs of one scene; `code`/counters are set when resuming."""

    index: int
    start_state: list[SceneObject]
    storyboard: SceneDescription
    code: str | None = None
    code_attempts: int = 0
    fix_attempts: int = 0


class SceneStore(Protocol):
    """Writes one scene's progress; implemented by `VideoService` (backend.md §6.5: the one
    place a pipeline gets a write callback beyond `JobContext`). Each call is its own short
    transaction."""

    async def scene_attempt(
        self, index: int, code: str, code_attempts: int, fix_attempts: int, error: str | None
    ) -> None: ...

    async def scene_rendered(
        self,
        index: int,
        code: str,
        code_attempts: int,
        fix_attempts: int,
        video: bytes,
        srt: str | None,
    ) -> None: ...

    async def scene_failed(self, index: int, error: str) -> None: ...


class Report(BaseModel):
    kind: str  # the V4 vocabulary
    text: str

    @property
    def line(self) -> str:
        first = self.text.strip().split("\n", 1)[0]
        return f"{self.kind}: {first}" if not first.startswith(f"{self.kind}:") else first


def report_from(error: SceneError | None, code: str) -> Report:
    if error is None:
        return Report(kind="runtime", text="runtime: the render failed without a report")
    kind = error.kind
    if kind == "memory":
        # Reported to V4 like a timeout: the scene is too heavy (sandbox.md §3).
        return Report(
            kind="timeout",
            text=f"timeout: the render ran out of memory; {error.message}. Use fewer or "
            "simpler objects, fewer updaters and shorter run_times.",
        )
    prefix = f"{kind}: "
    if error.step is not None and not error.message.startswith("step"):
        prefix += f"step {error.step}: "
    text = prefix + error.message
    if error.line is not None:
        lines = code.split("\n")
        source = lines[error.line - 1].strip() if 0 < error.line <= len(lines) else ""
        text += f", line {error.line}" + (f": {source}" if source else "")
    if error.traceback:
        text += "\n" + error.traceback[-TRACEBACK_CHARS:]
    return Report(kind=kind, text=text)


def seed_for(code: str) -> int:
    """Deterministic per code version, so a re-render of the same code gives the same video."""
    return int.from_bytes(hashlib.sha256(code.encode()).digest()[:4], "big") & 0x7FFFFFFF


class SceneRenderer:
    def __init__(
        self,
        *,
        coder: SceneCoder,
        sandbox: SandboxClient,
        code_llm: LLM,
        fix_llm: LLM,
        store: SceneStore,
    ) -> None:
        self.coder = coder
        self.sandbox = sandbox
        self.code_llm = code_llm
        self.fix_llm = fix_llm
        self.store = store

    def _storyboard(self, work: SceneWork) -> dict[str, object]:
        return {
            "scene_index": work.index,
            "start_state": [o.model_dump() for o in work.start_state],
            "steps": [s.model_dump() for s in work.storyboard.steps],
        }

    async def run(self, work: SceneWork) -> bool:
        """True if the scene was rendered and saved; False if it failed."""
        history: list[str] = []  # one line per error, over all code versions
        code_attempts = work.code_attempts
        resume_code = work.code if work.code_attempts > 0 else None
        fixes = work.fix_attempts if resume_code else 0
        last_error = ""
        while resume_code is not None or code_attempts < MAX_CODE_VERSIONS:
            if resume_code is not None:
                # The stored code is already extracted; `_try` expects the model's answer
                # shape (one ```python block), so wrap it again.
                raw, resume_code = f"```python\n{resume_code}```", None
            else:
                code_attempts += 1
                fixes = 0
                raw = await self.coder.write(
                    self.code_llm, work.start_state, work.storyboard, list(history)
                )
            version_errors: list[str] = []
            while True:
                code, report, rendered = await self._try(work, raw)
                if rendered is not None:
                    video, srt = rendered
                    await self.store.scene_rendered(
                        work.index, code, code_attempts, fixes, video, srt
                    )
                    return True
                assert report is not None
                last_error = report.text
                version_errors.append(report.line)
                await self.store.scene_attempt(work.index, code, code_attempts, fixes, report.text)
                if fixes >= MAX_FIXES:
                    break
                fixes += 1
                raw = await self.coder.fix(
                    self.fix_llm,
                    work.start_state,
                    work.storyboard,
                    code,
                    report.kind,
                    report.text,
                    version_errors[:-1],
                )
            history += version_errors
        await self.store.scene_failed(work.index, last_error)
        return False

    async def _try(
        self, work: SceneWork, raw: str
    ) -> tuple[str, Report | None, tuple[bytes, str | None] | None]:
        """Checks, draft render, final render. Returns the code and either the error report or
        the final video and subtitles."""
        code = extract_code(raw)
        if code is None:
            return (
                raw,
                Report(
                    kind="syntax",
                    text="syntax: the answer must be exactly one ```python code block and "
                    "nothing else",
                ),
                None,
            )
        problem = CodeChecker.check(code, len(work.storyboard.steps))
        if problem is not None:
            return code, Report(kind=problem.kind, text=f"{problem.kind}: {problem.message}"), None
        storyboard = self._storyboard(work)
        seed = seed_for(code)
        draft = await self.sandbox.render_scene(code, storyboard, "draft", seed)
        if not draft.ok:
            return code, report_from(draft.error, code), None
        final = await self.sandbox.render_scene(code, storyboard, "final", seed)
        if not final.ok:
            return code, report_from(final.error, code), None
        video = _decode(final)
        if video is None:
            return code, Report(kind="runtime", text="runtime: the render returned no video"), None
        return code, None, (video, final.srt)


def _decode(result: RenderResult) -> bytes | None:
    if not result.video_b64:
        return None
    try:
        return base64.b64decode(result.video_b64, validate=True)
    except ValueError:
        return None

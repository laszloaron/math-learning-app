"""Request and response models of the sandbox API (docs/sandbox.md §3). The backend keeps its own
copy (architecture.md §8: no shared code); the storyboard models come from `lesson.storyboard`,
the same ones the scene process loads.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from lesson.storyboard import Storyboard

MAX_PYTHON_CHARS = 20_000
MAX_SCENE_CHARS = 60_000
MAX_FORMULAS = 50
MAX_FORMULA_CHARS = 500


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- /python/run ------------------------------------------------------------------------------

PythonErrorKind = Literal[
    "syntax", "import", "runtime", "no_answer", "not_scalar", "not_finite", "timeout", "memory"
]


class PythonRunRequest(_Request):
    code: str = Field(max_length=MAX_PYTHON_CHARS)
    timeout_s: float = Field(default=10, gt=0, le=10)


class PythonError(BaseModel):
    kind: PythonErrorKind
    message: str
    line: int | None = None


class PythonRunResponse(BaseModel):
    ok: bool
    value: float | None = None
    error: PythonError | None = None
    duration_ms: int | None = None


# --- /manim/render-latex ----------------------------------------------------------------------


class LatexRequest(_Request):
    formulas: list[Annotated[str, Field(max_length=MAX_FORMULA_CHARS)]] = Field(
        min_length=1, max_length=MAX_FORMULAS
    )


class LatexResult(BaseModel):
    ok: bool
    error: str | None = None


class LatexResponse(BaseModel):
    results: list[LatexResult]


# --- /manim/render-scene ----------------------------------------------------------------------

SceneErrorKind = Literal[
    "syntax", "import", "runtime", "state", "timing", "layout", "timeout", "memory"
]


class RenderRequest(_Request):
    code: str = Field(max_length=MAX_SCENE_CHARS)
    storyboard: Storyboard
    quality: Literal["draft", "final"]
    seed: int = Field(default=0, ge=0, le=2**31 - 1)


class SceneError(BaseModel):
    kind: SceneErrorKind
    step: int | None = None
    ids: list[str] = Field(default_factory=list)
    message: str
    line: int | None = None
    traceback: str | None = None


class Frame(BaseModel):
    step: int
    png_b64: str


class RenderResponse(BaseModel):
    ok: bool
    video_b64: str | None = None
    srt: str | None = None
    duration_s: float | None = None
    width: int | None = None
    height: int | None = None
    step_end_times: list[float] | None = None
    # V5 (visual review) is not in v1, so no frames are cut: always empty (sandbox.md §6.1 step 7).
    frames: list[Frame] = Field(default_factory=list)
    render_ms: int | None = None
    error: SceneError | None = None


# --- /video/assemble --------------------------------------------------------------------------


class AssembleManifest(_Request):
    """The `manifest` form field: scene part names in playing order, e.g.
    {"scenes": [{"video": "scene_0.mp4", "srt": "scene_0.srt"}, ...]}."""

    class Part(_Request):
        video: str = Field(max_length=200)
        srt: str | None = Field(default=None, max_length=200)

    scenes: list[Part] = Field(min_length=1, max_length=20)


class AssembleResponse(BaseModel):
    ok: bool
    video_b64: str | None = None
    srt: str | None = None
    duration_s: float | None = None
    error: str | None = None


# --- /lesson/api, /health ---------------------------------------------------------------------


class LessonApi(BaseModel):
    lesson_version: str
    manim_version: str
    api_doc: str


class QueueStatus(BaseModel):
    running: int
    waiting: int


class Health(BaseModel):
    status: str
    manim_version: str
    queues: dict[str, QueueStatus]

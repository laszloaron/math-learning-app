"""Scene renders (docs/sandbox.md §6, §9): the golden scenes render at draft and final quality
with a verified artifact, and the failure fixtures give the exact V4 error report.
Slow, needs LaTeX/Cairo/ffmpeg: run in the container (marker `render`).

Set SANDBOX_KEEP_RENDERS=<dir> to keep the golden videos for a human look (the joint test).
"""

import base64
import os
import warnings
from pathlib import Path
from typing import Any

import pytest

from conftest import GOLDEN, golden, step, text_object
from sandbox import manim_runner
from sandbox.manim_runner import render_scene
from sandbox.schemas import RenderRequest, RenderResponse

pytestmark = pytest.mark.render


async def render(code: str, storyboard: dict[str, Any], quality: str = "draft") -> RenderResponse:
    request = RenderRequest.model_validate(
        {"code": code, "storyboard": storyboard, "quality": quality, "seed": 7}
    )
    return await render_scene(request)


def keep(name: str, response: RenderResponse) -> None:
    target = os.environ.get("SANDBOX_KEEP_RENDERS")
    if not target or not response.video_b64:
        return
    try:
        Path(target).mkdir(parents=True, exist_ok=True)
        Path(target, f"{name}.mp4").write_bytes(base64.b64decode(response.video_b64))
        Path(target, f"{name}.srt").write_text(response.srt or "", encoding="utf-8")
    except OSError as exc:  # e.g. a bind mount the container user can't write
        warnings.warn(f"could not keep {name}: {exc}", stacklevel=2)


@pytest.mark.parametrize("name", GOLDEN)
@pytest.mark.parametrize("quality", ["draft", "final"])
async def test_golden_scene(name: str, quality: str) -> None:
    code, storyboard = golden(name)
    response = await render(code, storyboard, quality)
    assert response.ok, response.error
    keep(f"{name}-{quality}", response)
    total = sum(s["duration"] for s in storyboard["steps"])
    assert (response.width, response.height) == ((854, 480) if quality == "draft" else (1280, 720))
    assert response.duration_s == pytest.approx(total, abs=0.5)
    assert response.step_end_times is not None
    assert len(response.step_end_times) == len(storyboard["steps"])
    assert response.step_end_times[-1] == pytest.approx(total, abs=0.3)
    assert response.frames == []  # V5 is not in v1
    # One subcaption per step, with the step's narration.
    assert response.srt is not None
    for s in storyboard["steps"]:
        assert s["narration"] in response.srt


# --- failure fixtures: one per error kind ----------------------------------------------------

HEADER = "from manim import *\nfrom lesson import *\nimport numpy as np\n\n\n"
CLASS = "class GeneratedScene(LessonScene):\n    def construct(self):\n"

# Two steps; step 0 adds the text "label", step 1 adds the text "other".
BOARD = {
    "scene_index": 0,
    "start_state": [],
    "steps": [step(2, add=[text_object("label")]), step(2, add=[text_object("other")])],
}

GOOD_STEP_1 = (
    "        with self.step(1):\n"
    "            other = self.reg('other', place(Text('other'), 'bottom'))\n"
    "            self.play(FadeIn(other), run_time=0.5)\n"
)


def fixture(step0: str, step1: str = GOOD_STEP_1) -> str:
    return HEADER + CLASS + "        with self.step(0):\n" + step0 + step1


FAILURES: list[tuple[str, str, dict[str, Any], str]] = [
    (
        "layout_outside",
        fixture(
            "            label = self.reg('label', Text('label').move_to(RIGHT * 7))\n"
            "            self.play(FadeIn(label), run_time=0.5)\n"
        ),
        {"kind": "layout", "step": 0, "ids": ["label"]},
        "leaves the safe area on the right",
    ),
    (
        "layout_overlap",
        fixture(
            "            label = self.reg('label', place(Text('label'), 'bottom'))\n"
            "            self.play(FadeIn(label), run_time=0.5)\n"
        ),
        {"kind": "layout", "step": 1, "ids": ["label", "other"]},
        "'label' (text) overlaps 'other' (text)",
    ),
    (
        "timing",
        fixture(
            "            label = self.reg('label', place(Text('label'), 'main'))\n"
            "            self.play(FadeIn(label), run_time=3)\n"
        ),
        {"kind": "timing", "step": 0},
        "step 0 animations take 3.0 s; the step lasts 2.0 s",
    ),
    (
        "state_missing",
        fixture(
            "            label = place(Text('label'), 'main')\n"
            "            self.play(FadeIn(label), run_time=0.5)\n"
        ),
        {"kind": "state", "step": 0, "ids": ["label"]},
        "after step 0 registered {}; the storyboard expects {label}",
    ),
    (
        "state_stale_replacement",
        HEADER + CLASS + "        with self.step(0):\n"
        "            label = self.reg('label', place(Text('label'), 'main'))\n"
        "            self.play(FadeIn(label), run_time=0.5)\n"
        "        with self.step(1):\n"
        "            other = self.reg('other', place(Text('other'), 'bottom'))\n"
        "            self.play(ReplacementTransform(self.get('label'), place(Text('new'), 'main')),"
        " FadeIn(other), run_time=0.5)\n",
        {"kind": "state", "step": 1, "ids": ["label"]},
        "'label' is registered but not on screen",
    ),
    (
        "runtime_name",
        fixture("            self.play(GrowVector(Arrow()), run_time=0.5)\n"),
        {"kind": "runtime", "step": 0, "line": 9},
        "NameError: name 'GrowVector' is not defined",
    ),
    (
        "subtitle_removed",
        fixture(
            "            label = self.reg('label', place(Text('label'), 'main'))\n"
            "            self.play(FadeIn(label), run_time=0.5)\n"
            "            self.play(FadeOut(*self.mobjects), run_time=0.5)\n"
            "            self.add(label)\n"
        ),
        {"kind": "state", "step": 0},
        "the subtitle was removed",
    ),
    (
        "play_outside_a_step",
        HEADER + CLASS + "        self.play(Wait(run_time=0.5))\n"
        "        with self.step(0):\n"
        "            pass\n" + GOOD_STEP_1,
        {"kind": "state", "step": None},
        "outside a `with self.step(k):` block",
    ),
    (
        "memory",
        fixture("            big = np.ones(10**10)\n"),
        {"kind": "memory"},
        "",
    ),
]


@pytest.mark.parametrize(
    ("name", "code", "expected", "needle"), FAILURES, ids=[f[0] for f in FAILURES]
)
async def test_failure_report(name: str, code: str, expected: dict[str, Any], needle: str) -> None:
    response = await render(code, BOARD)
    assert not response.ok
    assert response.error is not None
    error = response.error.model_dump()
    for key, value in expected.items():
        assert error[key] == value, (name, error)
    assert needle in response.error.message


async def test_runtime_traceback_is_trimmed() -> None:
    runtime_fixture = next(f[1] for f in FAILURES if f[0] == "runtime_name")
    response = await render(runtime_fixture, BOARD)
    assert response.error is not None and response.error.traceback is not None
    traceback = response.error.traceback
    assert 'File "scene.py", line 9' in traceback
    assert "GrowVector" in traceback
    assert len(traceback) <= 2000
    assert traceback.count('File "') <= 3  # scene.py frames + the innermost one


async def test_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(manim_runner.TIMEOUT_S, "draft", 5)
    code = fixture(
        "            label = self.reg('label', place(Text('label'), 'main'))\n"
        "            self.play(FadeIn(label), run_time=1000)\n"
    )
    response = await render(code, BOARD)
    assert response.error is not None
    assert response.error.kind == "timeout"
    assert "did not finish in 5 s" in response.error.message

"""/video/assemble (docs/sandbox.md §3, §9 "Assembly detail")."""

import base64

import pytest

from conftest import golden
from sandbox.assemble import ScenePart, assemble, merge_srt
from sandbox.manim_runner import render_scene
from sandbox.schemas import RenderRequest

SRT_A = "1\n00:00:00,000 --> 00:00:03,000\nFirst scene.\n"
SRT_B = "1\n00:00:00,500 --> 00:00:02,000\nSecond scene.\n"


def test_merge_srt_shifts_by_measured_durations() -> None:
    merged = merge_srt([SRT_A, None, SRT_B], [3.04, 5.0, 2.0])
    assert "1\n00:00:00,000 --> 00:00:03,000\nFirst scene." in merged
    assert "2\n00:00:08,540 --> 00:00:10,040\nSecond scene." in merged


@pytest.mark.render
async def test_join_three_golden_scenes() -> None:
    parts: list[ScenePart] = []
    total = 0.0
    for name in ("dot_product", "eigenvectors", "softmax"):
        code, storyboard = golden(name)
        rendered = await render_scene(
            RenderRequest.model_validate(
                {"code": code, "storyboard": storyboard, "quality": "draft", "seed": 1}
            )
        )
        assert rendered.ok and rendered.video_b64 and rendered.duration_s
        total += rendered.duration_s
        parts.append(ScenePart(video=base64.b64decode(rendered.video_b64), srt=rendered.srt))

    joined = await assemble(parts)
    assert joined.ok, joined.error
    assert joined.duration_s == pytest.approx(total, abs=0.2)
    assert joined.srt is not None
    for name in ("dot_product", "eigenvectors", "softmax"):
        for step in golden(name)[1]["steps"]:
            assert step["narration"] in joined.srt


@pytest.mark.render
async def test_invalid_scene_is_ok_false() -> None:
    joined = await assemble([ScenePart(video=b"not a video", srt=None)])
    assert not joined.ok
    assert joined.error is not None and "scene 0" in joined.error

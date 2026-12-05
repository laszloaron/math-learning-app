"""Shared fixtures and markers (pyproject.toml):

- `linux`: needs Linux process control (rlimits, process groups); skipped on other systems.
- `render`: runs Manim/LaTeX/ffmpeg; skipped when they are missing. Run in the container:
  `docker compose -f compose.yaml -f compose.test.yaml run --rm sandbox-test`.
- `container`: isolation checks that only mean something in the real container; they run only
  when SANDBOX_CONTAINER_TEST=1 (set by compose.test.yaml).
"""

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest

SCENES = Path(__file__).parent / "scenes"
GOLDEN = ["dot_product", "gradient", "eigenvectors", "svd", "softmax", "kl_divergence"]


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    has_tools = all(shutil.which(tool) for tool in ("latex", "dvisvgm", "ffmpeg"))
    in_container = os.environ.get("SANDBOX_CONTAINER_TEST") == "1"
    for item in items:
        if "linux" in item.keywords and sys.platform != "linux":
            item.add_marker(pytest.mark.skip(reason="needs Linux process control"))
        if "render" in item.keywords and (sys.platform != "linux" or not has_tools):
            item.add_marker(pytest.mark.skip(reason="needs LaTeX, dvisvgm and ffmpeg on Linux"))
        if "container" in item.keywords and not in_container:
            item.add_marker(pytest.mark.skip(reason="only in the sandbox container"))


@pytest.fixture(autouse=True, scope="session")
def _manim_media_in_tmp(tmp_path_factory: pytest.TempPathFactory) -> None:
    """Text and MathTex built in the test process cache SVGs under Manim's media_dir (default
    ./media): keep them in a temp dir (the container's working directory is read-only)."""
    from manim import config

    config.media_dir = str(tmp_path_factory.mktemp("manim-media"))


def golden(name: str) -> tuple[str, dict[str, Any]]:
    """A golden scene's code and storyboard."""
    code = (SCENES / f"{name}.py").read_text(encoding="utf-8")
    storyboard = json.loads((SCENES / f"{name}.json").read_text(encoding="utf-8"))
    return code, storyboard


def text_object(obj_id: str, content: str = "label", zone: str = "main") -> dict[str, Any]:
    return {
        "id": obj_id,
        "kind": "text",
        "content": content,
        "zone": zone,
        "placement": "centered",
        "color": "white",
        "size": "medium",
    }


def step(duration: float = 2.0, **fields: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "narration": "A short line of narration.",
        "duration": duration,
        "add": [],
        "change": [],
        "remove": [],
        "animation": "",
        "focus": "none",
    }
    return base | fields

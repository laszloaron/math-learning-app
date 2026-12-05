"""The storyboard of one scene: Pydantic models, loading, and the computed state per step.

A copy of the backend's models (video-pipeline.md V2 `SceneDescription` + the computed start
state; architecture.md §8: no shared code). Pure Pydantic, no Manim: the sandbox service uses
the same models to validate /manim/render-scene requests (docs/sandbox.md §6.1 step 1).
"""

import json
import os
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

ObjectKind = Literal[
    "axes",
    "number_plane",
    "vector",
    "point",
    "line",
    "function_graph",
    "matrix",
    "formula",
    "text",
    "shape",
    "arrow",
    "brace",
]
ZoneName = Literal["title", "main", "left", "right", "bottom"]
ColorName = Literal["blue", "orange", "green", "red", "purple", "yellow", "grey", "white"]
SizeName = Literal["small", "medium", "large"]

TEXT_KINDS: frozenset[str] = frozenset({"text", "formula"})  # checked for overlaps

MAX_STEPS = 40
MAX_OBJECTS = 30

ENV_VAR = "LESSON_STORYBOARD"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SceneObject(_Strict):
    id: str = Field(min_length=1, max_length=64)
    kind: ObjectKind
    content: str = Field(max_length=2000)
    zone: ZoneName
    placement: str = Field(max_length=500)
    color: ColorName
    size: SizeName


class ObjectChange(_Strict):
    """`None` means unchanged."""

    id: str = Field(min_length=1, max_length=64)
    content: str | None = Field(default=None, max_length=2000)
    zone: ZoneName | None = None
    placement: str | None = Field(default=None, max_length=500)
    color: ColorName | None = None
    size: SizeName | None = None


class Step(_Strict):
    narration: str = Field(max_length=1000)
    # The backend enforces 1.5–10 s (video-pipeline.md step 2); here only what keeps a render sane.
    duration: float = Field(gt=0, le=60)
    add: list[SceneObject] = Field(default_factory=list, max_length=MAX_OBJECTS)
    change: list[ObjectChange] = Field(default_factory=list, max_length=MAX_OBJECTS)
    remove: list[str] = Field(default_factory=list, max_length=MAX_OBJECTS)
    animation: str = Field(default="", max_length=2000)
    focus: str = Field(default="", max_length=1000)


class Storyboard(_Strict):
    scene_index: int = Field(ge=0)
    start_state: list[SceneObject] = Field(default_factory=list, max_length=MAX_OBJECTS)
    steps: list[Step] = Field(min_length=1, max_length=MAX_STEPS)

    @model_validator(mode="after")
    def _states_are_consistent(self) -> Self:
        self.states()  # raises ValueError on an inconsistent storyboard
        return self

    def start(self) -> dict[str, SceneObject]:
        state: dict[str, SceneObject] = {}
        for obj in self.start_state:
            if obj.id in state:
                raise ValueError(f"start_state has the id {obj.id!r} twice")
            state[obj.id] = obj
        return state

    def states(self) -> list[dict[str, SceneObject]]:
        """The objects on screen after each step: add/change/remove applied to the start state
        (video-pipeline.md step 2: code computes the states, never the LLM)."""
        state = self.start()
        result: list[dict[str, SceneObject]] = []
        for k, step in enumerate(self.steps):
            state = dict(state)
            for obj_id in step.remove:
                if obj_id not in state:
                    raise ValueError(f"step {k} removes {obj_id!r}, which is not on screen")
                del state[obj_id]
            for change in step.change:
                if change.id not in state:
                    raise ValueError(f"step {k} changes {change.id!r}, which is not on screen")
                updates = change.model_dump(exclude={"id"}, exclude_none=True)
                state[change.id] = state[change.id].model_copy(update=updates)
            for obj in step.add:
                if obj.id in state:
                    raise ValueError(f"step {k} adds {obj.id!r}, which is already on screen")
                state[obj.id] = obj
            result.append(state)
        return result

    def kinds(self) -> dict[str, str]:
        """id -> kind of every object the scene ever shows."""
        found = {obj.id: obj.kind for obj in self.start_state}
        for step in self.steps:
            found.update({obj.id: obj.kind for obj in step.add})
        return found

    def end_times(self) -> list[float]:
        """The planned end of each step, from the scene start."""
        total = 0.0
        ends: list[float] = []
        for step in self.steps:
            total += step.duration
            ends.append(total)
        return ends


def load(path: str | os.PathLike[str] | None = None) -> Storyboard:
    """Read the storyboard the sandbox wrote next to the scene (LESSON_STORYBOARD)."""
    location = path or os.environ.get(ENV_VAR)
    if not location:
        raise RuntimeError(f"{ENV_VAR} is not set; the sandbox sets it for every render")
    return Storyboard.model_validate(json.loads(Path(location).read_text(encoding="utf-8")))

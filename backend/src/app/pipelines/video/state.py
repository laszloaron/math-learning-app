"""Storyboard models and `StateTracker` (docs/video-pipeline.md step 2, V2).

**Code computes the states**: it applies each step's add/change/remove to the start state; the
state after the last step is the next scene's start state. The LLM never writes a state.

The models mirror the sandbox's `lesson.storyboard` (architecture.md §8: no shared code), so the
sandbox validates exactly what is sent here.
"""

from typing import Literal

from pydantic import BaseModel

from app.llm.schema import register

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


class SceneObject(BaseModel):
    id: str
    kind: ObjectKind
    content: str
    zone: ZoneName
    placement: str
    color: ColorName
    size: SizeName


class ObjectChange(BaseModel):
    """`None` means unchanged."""

    id: str
    content: str | None
    zone: ZoneName | None
    placement: str | None
    color: ColorName | None
    size: SizeName | None


class Step(BaseModel):
    narration: str
    duration: float
    add: list[SceneObject]
    change: list[ObjectChange]
    remove: list[str]
    animation: str
    focus: str


@register
class SceneDescription(BaseModel):
    steps: list[Step]


State = dict[str, SceneObject]


class StateError(ValueError):
    pass


class StateTracker:
    """Pure code: no I/O, no LLM."""

    @staticmethod
    def apply(start: list[SceneObject], steps: list[Step]) -> list[State]:
        """The state after each step. Raises `StateError` with a message the model can act on
        (video-pipeline.md "V1r / V2r")."""
        state: State = {}
        for obj in start:
            state[obj.id] = obj
        states: list[State] = []
        for k, step in enumerate(steps):
            state = dict(state)
            for obj_id in step.remove:
                if obj_id not in state:
                    raise StateError(
                        f'Step {k} removes "{obj_id}", but it is not on screen. '
                        f"On screen: {_names(state)}."
                    )
                del state[obj_id]
            for change in step.change:
                if change.id not in state:
                    raise StateError(
                        f'Step {k} changes "{change.id}", but it is not on screen. '
                        f"On screen: {_names(state)}."
                    )
                updates = change.model_dump(exclude={"id"}, exclude_none=True)
                state[change.id] = state[change.id].model_copy(update=updates)
            for obj in step.add:
                if obj.id in state:
                    raise StateError(
                        f'Step {k} adds "{obj.id}", but it is already on screen. Use change '
                        "for an object that stays, or remove it first."
                    )
                state[obj.id] = obj
            states.append(state)
        return states

    @classmethod
    def end_state(cls, start: list[SceneObject], steps: list[Step]) -> list[SceneObject]:
        states = cls.apply(start, steps)
        final = states[-1] if states else {o.id: o for o in start}
        return list(final.values())


def _names(state: State) -> str:
    return ", ".join(state) or "nothing"

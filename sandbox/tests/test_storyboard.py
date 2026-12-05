"""Storyboard models and the computed states (video-pipeline.md step 2)."""

from typing import Any

import pytest
from pydantic import ValidationError

from conftest import GOLDEN, golden, step, text_object
from lesson.storyboard import Storyboard


def board(start: list[dict[str, Any]], *steps: dict[str, Any]) -> dict[str, Any]:
    return {"scene_index": 0, "start_state": start, "steps": list(steps)}


@pytest.mark.parametrize("name", GOLDEN)
def test_golden_storyboards_validate(name: str) -> None:
    Storyboard.model_validate(golden(name)[1])


def test_states_apply_add_change_remove() -> None:
    sb = Storyboard.model_validate(
        board(
            [text_object("a")],
            step(add=[text_object("b")]),
            step(change=[{"id": "a", "content": "new", "color": "red"}], remove=["b"]),
        )
    )
    first, second = sb.states()
    assert set(first) == {"a", "b"}
    assert set(second) == {"a"}
    assert second["a"].content == "new"
    assert second["a"].color == "red"
    assert second["a"].zone == "main"  # unchanged fields stay


def test_end_times_and_kinds() -> None:
    sb = Storyboard.model_validate(
        board([text_object("a")], step(1.5, add=[text_object("b")]), step(2.5))
    )
    assert sb.end_times() == [1.5, 4.0]
    assert sb.kinds() == {"a": "text", "b": "text"}


@pytest.mark.parametrize(
    "data",
    [
        board([], step(remove=["ghost"])),
        board([], step(change=[{"id": "ghost", "color": "red"}])),
        board([text_object("a")], step(add=[text_object("a")])),
        board([text_object("a"), text_object("a")], step()),
        board([], step(add=[text_object("a") | {"zone": "subtitles"}])),
        board([], step(add=[text_object("a") | {"color": "pink"}])),
        board([], step(duration=0)),
        board([]),
        board([], step(extra="field")),
    ],
)
def test_inconsistent_storyboards_fail(data: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Storyboard.model_validate(data)

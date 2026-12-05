"""The step checks, zones, place() and subtitles on constructed mobjects, without rendering
(docs/sandbox.md §9: `lesson.checks`). Nothing here needs LaTeX."""

import numpy as np
import pytest
from manim import Rectangle, Square, Text, VGroup

from lesson.checks import check_layout, check_state, check_timing, family_ids
from lesson.errors import LessonCheckError
from lesson.layout import MIN_SCALE, bounding_box, place, safe_area, subtitle_band, zones
from lesson.subtitles import make_subtitle

# --- timing ------------------------------------------------------------------------------------


def test_timing_within_tolerance() -> None:
    check_timing(1, 4.2, 4.0)


def test_timing_too_long() -> None:
    with pytest.raises(LessonCheckError) as err:
        check_timing(4, 6.5, 4.0)
    assert err.value.kind == "timing"
    assert err.value.message == "step 4 animations take 6.5 s; the step lasts 4.0 s"


# --- state -------------------------------------------------------------------------------------


def test_state_matches() -> None:
    a, b = Square(), Square()
    check_state(0, {"a": a, "b": b}, {"a", "b"}, family_ids([VGroup(a, b)]))


def test_state_missing_and_extra() -> None:
    a, c = Square(), Square()
    with pytest.raises(LessonCheckError) as err:
        check_state(2, {"a": a, "c": c}, {"a", "b"}, family_ids([a, c]))
    error = err.value
    assert error.kind == "state"
    assert error.step == 2
    assert error.ids == ["b", "c"]
    assert "after step 2 registered {a, c}; the storyboard expects {a, b}" in error.message


def test_state_registered_but_not_on_screen() -> None:
    """ReplacementTransform without self.replace leaves the registry pointing at a removed
    object (sandbox.md §7.3)."""
    old, new = Square(), Square()
    with pytest.raises(LessonCheckError) as err:
        check_state(1, {"v": old}, {"v"}, family_ids([new]))
    assert err.value.ids == ["v"]
    assert "not on screen" in err.value.message
    assert "self.replace" in err.value.message


def test_group_split_into_its_parts_is_on_screen() -> None:
    """Animating a part of a registered group makes Scene.add split the group in the scene's
    list; its parts are still drawn."""
    first, second = Square(), Square()
    group = VGroup(VGroup(first), second)
    check_state(2, {"bars": group}, {"bars"}, family_ids([first, VGroup(second)]))


def test_group_with_a_part_missing_is_not_on_screen() -> None:
    first, second = Square(), Square()
    with pytest.raises(LessonCheckError):
        check_state(2, {"bars": VGroup(first, second)}, {"bars"}, family_ids([first]))


def test_start_state_wording() -> None:
    with pytest.raises(LessonCheckError) as err:
        check_state(None, {}, {"axes"}, set())
    assert err.value.message.startswith("in the start state registered {}")


# --- layout ------------------------------------------------------------------------------------


def at(mob: Rectangle | Square | Text, x: float, y: float) -> Rectangle | Square | Text:
    return mob.move_to(np.array([x, y, 0.0]))


@pytest.mark.parametrize(
    ("x", "y", "side"),
    [(6.8, 0, "on the right"), (-6.8, 0, "on the left"), (0, 3.7, "at the top")],
)
def test_layout_outside_safe_area(x: float, y: float, side: str) -> None:
    box = at(Square(side_length=0.5), x, y)
    with pytest.raises(LessonCheckError) as err:
        check_layout(3, {"box": box}, {"box": "shape"})
    assert err.value.kind == "layout"
    assert err.value.ids == ["box"]
    assert f"'box' (shape) leaves the safe area {side}" in err.value.message
    assert "limit" in err.value.message


def test_layout_subtitle_band() -> None:
    box = at(Square(side_length=0.5), 0, subtitle_band().top - 0.1)
    with pytest.raises(LessonCheckError) as err:
        check_layout(0, {"box": box}, {"box": "shape"})
    assert "enters the subtitle band" in err.value.message


def test_layout_counts_the_stroke() -> None:
    """A thick outline just inside by its points is outside by what is drawn."""
    edge = safe_area().right
    box = Square(side_length=1, stroke_width=20).move_to(np.array([edge - 0.52, 0, 0]))
    bbox = bounding_box(box)
    assert bbox is not None and bbox.right > edge
    with pytest.raises(LessonCheckError):
        check_layout(0, {"box": box}, {"box": "shape"})


def test_number_plane_may_overflow() -> None:
    grid = Rectangle(width=20, height=12)
    check_layout(0, {"plane": grid}, {"plane": "number_plane"})


def test_text_overlap() -> None:
    a = at(Text("label one"), 0, 0)
    b = at(Text("label two"), 0.2, 0.05)
    with pytest.raises(LessonCheckError) as err:
        check_layout(3, {"v_label": a, "formula_1": b}, {"v_label": "text", "formula_1": "formula"})
    assert err.value.ids == ["formula_1", "v_label"]
    assert "overlaps" in err.value.message


def test_shapes_may_overlap_texts() -> None:
    label = at(Text("label"), 0, 0)
    box = at(Square(side_length=2), 0, 0)
    check_layout(0, {"label": label, "box": box}, {"label": "text", "box": "shape"})


def test_separate_texts_pass() -> None:
    a = at(Text("left"), -3, 0)
    b = at(Text("right"), 3, 0)
    check_layout(0, {"a": a, "b": b}, {"a": "text", "b": "text"})


# --- zones and place() -------------------------------------------------------------------------


def test_zones_are_inside_the_safe_area_and_above_the_band() -> None:
    safe, band = safe_area(), subtitle_band()
    for box in zones().values():
        assert safe.left <= box.left < box.right <= safe.right
        assert band.top <= box.bottom < box.top <= safe.top
    assert zones()["left"].right < zones()["right"].left


@pytest.mark.parametrize("zone", ["title", "main", "left", "right", "bottom"])
def test_place_fits_the_zone(zone: str) -> None:
    mob = place(Rectangle(width=1.5, height=0.4), zone)
    box, target = bounding_box(mob), zones()[zone]
    assert box is not None
    assert target.left <= box.left and box.right <= target.right
    assert target.bottom <= box.bottom and box.top <= target.top


def test_place_never_scales_up() -> None:
    mob = place(Rectangle(width=1, height=0.3, stroke_width=0), "main")
    assert mob.width == pytest.approx(1)


def test_place_scales_down() -> None:
    mob = place(Rectangle(width=20, height=1, stroke_width=0), "main")
    assert mob.width <= zones()["main"].width


def test_place_refuses_unreadable_scale() -> None:
    too_big = Rectangle(width=zones()["main"].width / (MIN_SCALE * 0.9), height=1)
    with pytest.raises(LessonCheckError) as err:
        place(too_big, "main")
    assert err.value.kind == "layout"
    assert "split it" in err.value.message


def test_place_align() -> None:
    target = zones()["right"]
    mob = place(Square(side_length=1, stroke_width=0), "right", "top_left")
    assert mob.get_left()[0] == pytest.approx(target.left + 0.1)
    assert mob.get_top()[1] == pytest.approx(target.top - 0.1)


def test_place_unknown_zone() -> None:
    with pytest.raises(LessonCheckError, match="unknown zone"):
        place(Square(), "center")


# --- subtitles ---------------------------------------------------------------------------------


def test_subtitle_fits_the_band_in_two_lines() -> None:
    narration = (
        "The orange arrow is the gradient, and it always points in the direction in which "
        "the function grows fastest"
    )
    subtitle = make_subtitle(narration)
    backdrop, lines = subtitle.submobjects
    band = subtitle_band()
    assert 1 <= len(lines.submobjects) <= 2
    box = bounding_box(lines)
    assert box is not None
    assert band.left <= box.left and box.right <= band.right
    assert band.bottom <= box.bottom and box.top <= band.top
    assert backdrop.width == pytest.approx(14.2, abs=0.1)
    words = " ".join(str(getattr(line, "original_text", "")) for line in lines.submobjects)
    assert words.split() == narration.split()  # nothing is shortened

"""Every component lands inside its zone (docs/sandbox.md §9 "lesson components").

The checks use the constructed mobjects' drawn bounding boxes, which is what the step checks see;
the golden scenes (test_render.py) render every component. Components with formulas need LaTeX
(marker `render`)."""

import pytest
from manim import Mobject

import lesson
from lesson.api_doc import build, lesson_version
from lesson.layout import bounding_box, zones


def inside(mob: Mobject, zone: str) -> None:
    box, target = bounding_box(mob), zones()[zone]
    assert box is not None
    tolerance = 0.01
    assert box.left >= target.left - tolerance, (zone, box)
    assert box.right <= target.right + tolerance, (zone, box)
    assert box.bottom >= target.bottom - tolerance, (zone, box)
    assert box.top <= target.top + tolerance, (zone, box)


@pytest.mark.parametrize("zone", ["title", "main"])
def test_title_card(zone: str) -> None:
    inside(lesson.TitleCard("Eigenvectors", "directions a matrix only stretches", zone=zone), zone)


@pytest.mark.parametrize("zone", ["main", "left", "right"])
def test_vector_on_axes(zone: str) -> None:
    axes = lesson.VectorOnAxes(x_range=(-1, 5), y_range=(-1, 4), zone=zone)
    inside(axes, zone)
    tip = axes.vector((2, 1)).get_end()
    assert tip == pytest.approx(axes.c2p(2, 1))  # coordinates stay exact after place()


def test_matrix_transform_starts_inside_its_zone() -> None:
    plane = lesson.MatrixTransform([[2, 1], [1, 2]], x_range=(-4, 4), y_range=(-3, 3))
    inside(plane, "main")
    unit_x = plane.c2p(1, 0) - plane.c2p(0, 0)
    unit_y = plane.c2p(0, 1) - plane.c2p(0, 0)
    assert unit_x[0] == pytest.approx(unit_y[1])  # equal units: the drawn map is the matrix


def test_matrix_transform_needs_2x2() -> None:
    with pytest.raises(ValueError):
        lesson.MatrixTransform([[1, 2, 3], [4, 5, 6]])


@pytest.mark.parametrize("zone", ["main", "bottom"])
def test_number_line_value(zone: str) -> None:
    line = lesson.NumberLineValue(x_range=(0, 1, 0.25), value=0.3, zone=zone)
    inside(line, zone)
    line.move_to_value(0.8)
    assert line.value == 0.8


@pytest.mark.parametrize("zone", ["left", "right", "main"])
def test_probability_bars(zone: str) -> None:
    bars = lesson.ProbabilityBars([0.1, 0.7, 0.2], labels=["cat", "dog", "fox"], zone=zone)
    inside(bars, zone)
    bars.set_values([0.3, 0.4, 0.3])
    assert bars.values == [0.3, 0.4, 0.3]


def test_probability_bars_need_one_label_per_value() -> None:
    with pytest.raises(ValueError):
        lesson.ProbabilityBars([0.5, 0.5], labels=["a"])


def test_unknown_color_name() -> None:
    with pytest.raises(ValueError, match="unknown color"):
        lesson.TitleCard("x", color="pink")


@pytest.mark.render
def test_formula_reveal_and_highlight() -> None:
    eq = lesson.FormulaReveal(r"A\mathbf{v}", "=", r"\lambda\mathbf{v}")
    inside(lesson.place(eq, "title"), "title")
    assert all(part.get_fill_opacity() == 0 for part in eq.submobjects)
    eq.reveal(0)
    lesson.HighlightTerm(eq, r"\lambda\mathbf{v}")
    with pytest.raises(ValueError, match="not a separate part"):
        lesson.HighlightTerm(eq, r"\mu")


# --- the {{helper_api}} text -------------------------------------------------------------------


def test_api_doc_covers_the_public_api() -> None:
    text = build()
    for name in lesson.__all__:
        assert name in text
    for method in (
        "self.reg(",
        "self.replace(",
        "self.unreg_all(",
        ".vector(",
        ".apply(",
        ".reveal(",
    ):
        assert method in text
    assert "manim.mobject" not in text  # module paths are stripped


def test_lesson_version_is_stable() -> None:
    assert lesson_version() == lesson_version()
    assert lesson_version().startswith(lesson.__version__ + "+")

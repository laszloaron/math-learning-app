"""Coordinate components: VectorOnAxes, MatrixTransform, NumberLineValue."""

from collections.abc import Callable, Sequence

import numpy as np
from manim import (
    DOWN,
    LEFT,
    UP,
    UR,
    Animation,
    AnimationGroup,
    ApplyMatrix,
    Arrow,
    Axes,
    Dot,
    MathTex,
    Mobject,
    NumberLine,
    NumberPlane,
    Text,
    Triangle,
    VGroup,
)

from lesson.components._common import ColorLike, color_of, label_text, number_text, size_of
from lesson.layout import place

TICK_LABEL_SIZE = 20
Range = Sequence[float]


def _ticks(lo: float, hi: float, step: float) -> list[float]:
    count = int(np.floor((hi - lo) / step + 1e-9))
    return [round(lo + i * step, 10) for i in range(count + 1)]


def _range(values: Range) -> tuple[float, float, float]:
    if len(values) == 2:
        return float(values[0]), float(values[1]), 1.0
    if len(values) == 3:
        return float(values[0]), float(values[1]), float(values[2])
    raise ValueError("a range is (min, max) or (min, max, step)")


class _Coordinates:
    """vector(), point() and label() for the coordinate components."""

    # Only an annotation: a stub method here would shadow Axes.c2p in the MRO.
    c2p: Callable[..., np.ndarray]

    def vector(
        self, coords: Sequence[float], color: ColorLike = "blue", start: Sequence[float] = (0, 0)
    ) -> Arrow:
        """An arrow from `start` (default the origin) to `coords`, in this system's coordinates."""
        return Arrow(
            self.c2p(*start),
            self.c2p(*coords),
            buff=0,
            color=color_of(color),
            stroke_width=5,
            max_tip_length_to_length_ratio=0.2,
        )

    def point(self, coords: Sequence[float], color: ColorLike = "yellow") -> Dot:
        """A dot at `coords`."""
        return Dot(self.c2p(*coords), color=color_of(color), radius=0.08)

    def label(
        self,
        target: Mobject,
        text: str,
        color: ColorLike = "white",
        size: str | float = "small",
        direction: np.ndarray = UR,
        tex: bool = False,
    ) -> Mobject:
        """A label next to `target` (next to the tip for an arrow), 0.15 away.

        Text by default; `tex=True` makes it a MathTex (for symbols like \\mathbf{v})."""
        mob: Mobject = (
            MathTex(text, color=color_of(color), font_size=size_of(size))
            if tex
            else label_text(text, color, size)
        )
        anchor = target.get_end() if isinstance(target, Arrow) else target
        mob.next_to(anchor, direction, buff=0.15)
        return mob


def _add_tick_labels(
    axes: Axes, x: tuple[float, float, float], y: tuple[float, float, float]
) -> VGroup:
    labels = VGroup()
    for value in _ticks(*x):
        if value != 0:
            labels.add(
                Text(number_text(value), font_size=TICK_LABEL_SIZE, color=color_of("grey")).next_to(
                    axes.c2p(value, 0), DOWN, buff=0.12
                )
            )
    for value in _ticks(*y):
        if value != 0:
            labels.add(
                Text(number_text(value), font_size=TICK_LABEL_SIZE, color=color_of("grey")).next_to(
                    axes.c2p(0, value), LEFT, buff=0.12
                )
            )
    return labels


class VectorOnAxes(_Coordinates, Axes):
    """Axes with equal units on x and y, Text tick numbers, fitted into a zone.

        axes = VectorOnAxes(x_range=(-1, 5), y_range=(-1, 4), zone="left")
        v = axes.vector((2, 1), color="blue")          # Arrow from the origin to (2, 1)
        v_label = axes.label(v, "v", color="blue")     # Text next to the tip
        p = axes.point((3, 2), color="yellow")         # Dot

    x_range / y_range: (min, max) or (min, max, tick step); include 0. numbers=False drops the
    tick numbers. The axes are placed with place(); coordinates stay exact after placing.
    """

    def __init__(
        self,
        x_range: Range = (-1, 5),
        y_range: Range = (-1, 4),
        zone: str = "main",
        align: str = "center",
        color: ColorLike = "grey",
        numbers: bool = True,
    ) -> None:
        x, y = _range(x_range), _range(y_range)
        Axes.__init__(
            self,
            x_range=list(x),
            y_range=list(y),
            x_length=x[1] - x[0],
            y_length=y[1] - y[0],
            axis_config={
                "color": color_of(color),
                "include_tip": True,
                "tip_width": 0.2,
                "tip_height": 0.2,
            },
        )
        if numbers:
            self.add(_add_tick_labels(self, x, y))
        place(self, zone, align)


class MatrixTransform(_Coordinates, NumberPlane):
    """A coordinate grid that a 2×2 matrix transforms (with everything drawn on it).

        plane = MatrixTransform([[2, 1], [1, 3]], x_range=(-4, 4), y_range=(-3, 3), zone="main")
        v = plane.vector((1, 1), color="orange")
        self.play(plane.apply(v), run_time=2)          # ApplyMatrix on the grid and v

    apply(*mobjects) transforms the grid and the given mobjects about the grid's origin; they
    stay the same objects, so their registrations stay valid. Units are equal on both axes, so
    the drawn transform is exactly the matrix.
    """

    def __init__(
        self,
        matrix: Sequence[Sequence[float]],
        x_range: Range = (-4, 4),
        y_range: Range = (-3, 3),
        zone: str = "main",
        align: str = "center",
        color: ColorLike = "blue",
    ) -> None:
        self.matrix = np.array(matrix, dtype=float)
        if self.matrix.shape != (2, 2):
            raise ValueError("MatrixTransform needs a 2×2 matrix")
        x, y = _range(x_range), _range(y_range)
        NumberPlane.__init__(
            self,
            x_range=list(x),
            y_range=list(y),
            x_length=x[1] - x[0],
            y_length=y[1] - y[0],
            background_line_style={
                "stroke_color": color_of(color),
                "stroke_width": 1.5,
                "stroke_opacity": 0.6,
            },
        )
        place(self, zone, align)

    def apply(
        self, *mobjects: Mobject, matrix: Sequence[Sequence[float]] | None = None
    ) -> Animation:
        """ApplyMatrix(matrix or self.matrix) on the grid and `mobjects`, about the origin."""
        used = self.matrix if matrix is None else np.array(matrix, dtype=float)
        origin = self.c2p(0, 0)
        return AnimationGroup(
            *(ApplyMatrix(used, mob, about_point=origin) for mob in (self, *mobjects))
        )


class NumberLineValue(VGroup):
    """A number line with Text numbers and a marker at a value, with an optional label.

        line = NumberLineValue(x_range=(0, 1, 0.25), value=0.3, label="p", zone="bottom")
        self.play(line.move_to_value(0.8), run_time=1.5)

    `line.marker` is the triangle, `line.line` the NumberLine, `line.value` the current value.
    """

    def __init__(
        self,
        x_range: Range = (0, 1, 0.25),
        value: float = 0.0,
        label: str | None = None,
        color: ColorLike = "yellow",
        length: float = 8.0,
        zone: str = "main",
        align: str = "center",
    ) -> None:
        super().__init__()
        x = _range(x_range)
        self.value = float(value)
        self.line = NumberLine(x_range=list(x), length=length, color=color_of("grey"))
        numbers = VGroup(
            *(
                Text(number_text(v), font_size=TICK_LABEL_SIZE, color=color_of("grey")).next_to(
                    self.line.n2p(v), DOWN, buff=0.15
                )
                for v in _ticks(*x)
            )
        )
        self.marker = (
            Triangle(color=color_of(color), fill_opacity=1)
            .scale(0.12)
            .rotate(np.pi)
            .next_to(self.line.n2p(self.value), UP, buff=0.05)
        )
        self.label = label_text(label, color) if label else None
        self.add(self.line, numbers, self.marker)
        if self.label is not None:
            self.label.next_to(self.marker, UP, buff=0.1)
            self.add(self.label)
        place(self, zone, align)

    def move_to_value(self, value: float) -> Animation:
        """Animate the marker (and its label) to `value`."""
        shift = self.line.n2p(float(value)) - self.line.n2p(self.value)
        self.value = float(value)
        parts: list[Mobject] = [self.marker]
        if self.label is not None:
            parts.append(self.label)
        return AnimationGroup(*(part.animate.shift(shift) for part in parts))  # pyright: ignore[reportArgumentType]

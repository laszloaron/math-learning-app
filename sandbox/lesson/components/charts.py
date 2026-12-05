"""ProbabilityBars: a bar chart of a distribution (softmax, KL divergence)."""

from collections.abc import Sequence

import numpy as np
from manim import (
    DOWN,
    UP,
    Animation,
    AnimationGroup,
    Line,
    Rectangle,
    Text,
    Transform,
    VGroup,
)

from lesson.components._common import ColorLike, color_of, number_text
from lesson.layout import place

VALUE_SIZE = 20
LABEL_SIZE = 24


def _p(x: float, y: float) -> np.ndarray:
    return np.array([x, y, 0.0])


class ProbabilityBars(VGroup):
    """Bars for a list of values (e.g. probabilities), with Text labels under the bars and the
    values above them.

        p = ProbabilityBars([0.1, 0.7, 0.2], labels=["cat", "dog", "fox"], zone="left")
        self.play(p.set_values([0.3, 0.4, 0.3]), run_time=1.5)

    max_value fixes the top of the scale (default 1, or the largest value if it is above 1).
    `p.bars[i]` is bar i, `p.values` the current values. set_values() morphs the bars and the
    value numbers in place, so the object and its registration stay the same.
    """

    def __init__(
        self,
        values: Sequence[float],
        labels: Sequence[str] | None = None,
        color: ColorLike = "blue",
        max_value: float | None = None,
        height: float = 3.0,
        bar_width: float = 0.6,
        gap: float = 0.35,
        decimals: int = 2,
        zone: str = "main",
        align: str = "center",
    ) -> None:
        super().__init__()
        if not values:
            raise ValueError("ProbabilityBars needs at least one value")
        if labels is not None and len(labels) != len(values):
            raise ValueError("ProbabilityBars needs one label per value")
        self.values = [float(v) for v in values]
        self.max_value = max_value or max(1.0, *self.values)
        self.full_height = height
        self.bar_width = bar_width
        self.decimals = decimals
        self.color = color_of(color)
        step = bar_width + gap
        self._xs = [i * step for i in range(len(values))]
        width = self._xs[-1] + bar_width

        self.baseline = Line(_p(-gap / 2, 0), _p(width - bar_width / 2 + gap / 2, 0))
        self.baseline.set_color(color_of("grey"))
        self.bars = VGroup(*(self._bar(i, v) for i, v in enumerate(self.values)))
        self.value_labels = VGroup(*(self._value(i, v) for i, v in enumerate(self.values)))
        self.labels = VGroup(
            *(
                Text(text, font_size=LABEL_SIZE, color=color_of("white")).next_to(
                    _p(self._xs[i], 0), DOWN, buff=0.15
                )
                for i, text in enumerate(labels or [])
            )
        )
        self.add(self.baseline, self.bars, self.value_labels, self.labels)
        place(self, zone, align)

    def _height(self, value: float) -> float:
        return max(0.01, self.full_height * max(0.0, value) / self.max_value)

    def _bar(self, i: int, value: float) -> Rectangle:
        bar = Rectangle(
            width=self.bar_width,
            height=self._height(value),
            color=self.color,
            fill_color=self.color,
            fill_opacity=0.85,
            stroke_width=0,
        )
        return bar.move_to(_p(self._xs[i], self._height(value) / 2))

    def _value(self, i: int, value: float) -> Text:
        return Text(number_text(value, self.decimals), font_size=VALUE_SIZE).next_to(
            _p(self._xs[i], self._height(value)), UP, buff=0.1
        )

    def set_values(self, values: Sequence[float]) -> Animation:
        """Animate the bars and their numbers to new values (same count)."""
        if len(values) != len(self.values):
            raise ValueError(f"set_values needs {len(self.values)} values, got {len(values)}")
        # place() may have scaled the group: build the targets at the bars' current scale,
        # standing on the same baseline point.
        animations: list[Animation] = []
        for i, value in enumerate(values):
            old = self.bars[i]
            scale = old.width / self.bar_width
            bar = self._bar(i, float(value)).scale(scale)
            bar.move_to(old.get_bottom(), aligned_edge=DOWN)
            number = self._value(i, float(value)).scale(scale)
            number.next_to(bar, UP, buff=0.1 * scale)
            animations += [Transform(old, bar), Transform(self.value_labels[i], number)]
        self.values = [float(v) for v in values]
        return AnimationGroup(*animations)

from manim import *
from lesson import *
import numpy as np


class GeneratedScene(LessonScene):
    def construct(self):
        with self.step(0):
            plane = self.reg(
                "plane", MatrixTransform([[2, 1], [1, 2]], x_range=(-4, 4), y_range=(-3, 3))
            )
            v = self.reg("v", plane.vector((1, 1), color="orange"))
            w = self.reg("w", plane.vector((1, 0), color="blue"))
            self.play(Create(plane), run_time=2)
            self.play(GrowArrow(v), GrowArrow(w), run_time=1)

        with self.step(1):
            plane = self.get("plane")
            self.play(plane.apply(self.get("v"), self.get("w")), run_time=3)

        with self.step(2):
            eq = FormulaReveal(r"A\mathbf{v}", "=", "3", r"\mathbf{v}")
            self.add(self.reg("eq", place(eq, "title")))
            self.play(eq.reveal(0), run_time=1)
            self.play(eq.reveal(1, 2, 3), run_time=1)
            self.play(HighlightTerm(eq, "3", color="yellow"), run_time=1)

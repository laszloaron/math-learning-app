from manim import *
from lesson import *
import numpy as np


class GeneratedScene(LessonScene):
    def construct(self):
        with self.step(0):
            plane = self.reg(
                "plane", MatrixTransform([[2, 1], [0, 1]], x_range=(-4, 4), y_range=(-3, 3))
            )
            unit = np.linalg.norm(plane.c2p(1, 0) - plane.c2p(0, 0))
            circle = Circle(radius=unit, color=COLORS["yellow"]).move_to(plane.c2p(0, 0))
            self.reg("circle", circle)
            self.play(Create(plane), run_time=2)
            self.play(Create(circle), run_time=1)

        with self.step(1):
            self.play(self.get("plane").apply(self.get("circle")), run_time=3)

        with self.step(2):
            svd = MathTex("A", "=", "U", r"\Sigma", "V^T")
            self.reg("svd", place(svd, "title"))
            self.play(Write(svd), run_time=1.5)
            self.play(HighlightTerm(svd, r"\Sigma", color="orange", mode="color"), run_time=1)

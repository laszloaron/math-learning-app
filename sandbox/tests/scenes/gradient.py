from manim import *
from lesson import *
import numpy as np


class GeneratedScene(LessonScene):
    def construct(self):
        with self.step(0):
            axes = self.reg("axes", VectorOnAxes(x_range=(-2, 3), y_range=(-2, 3), zone="left"))
            f = self.reg("f_formula", place(MathTex("f(x, y) = x^2 + y^2"), "right", "top"))
            self.play(Create(axes), run_time=1.5)
            self.play(Write(f), run_time=1.5)

        with self.step(1):
            axes = self.get("axes")
            radius = np.linalg.norm(axes.c2p(1, 1) - axes.c2p(0, 0))
            level = Circle(radius=radius, color=COLORS["grey"]).move_to(axes.c2p(0, 0))
            self.reg("level", level)
            p = self.reg("p", axes.point((1, 1), color="yellow"))
            self.play(Create(level), run_time=1.5)
            self.play(FadeIn(p), run_time=0.5)

        with self.step(2):
            axes = self.get("axes")
            grad = self.reg("grad", axes.vector((2, 2), color="red", start=(1, 1)))
            g = MathTex(r"\nabla f = (2x,\ 2y)", color=COLORS["red"])
            self.reg("grad_formula", place(g, "right", "bottom"))
            self.play(GrowArrow(grad), run_time=1.5)
            self.play(Write(g), run_time=1.5)

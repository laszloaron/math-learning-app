from manim import *
from lesson import *
import numpy as np


class GeneratedScene(LessonScene):
    def construct(self):
        with self.step(0):
            title = self.reg("title", TitleCard("The dot product"))
            axes = self.reg("axes", VectorOnAxes(x_range=(-1, 4), y_range=(-1, 3), zone="left"))
            self.play(Write(title), Create(axes), run_time=2)

        with self.step(1):
            axes = self.get("axes")
            a = self.reg("a", axes.vector((3, 1), color="blue"))
            b = self.reg("b", axes.vector((1, 2), color="orange"))
            a_label = self.reg("a_label", axes.label(a, "a", color="blue", direction=RIGHT))
            b_label = self.reg("b_label", axes.label(b, "b", color="orange", direction=UP))
            self.play(GrowArrow(a), GrowArrow(b), run_time=1.5)
            self.play(FadeIn(a_label), FadeIn(b_label), run_time=1)

        with self.step(2):
            formula = MathTex(r"\mathbf{a}\cdot\mathbf{b}", "=", r"3\cdot 1 + 1\cdot 2", "=", "5")
            self.reg("formula", place(formula, "right"))
            self.play(Write(formula), run_time=2)
            self.play(HighlightTerm(formula, 4, color="yellow"), run_time=1)

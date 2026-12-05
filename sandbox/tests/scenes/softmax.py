from manim import *
from lesson import *
import numpy as np


class GeneratedScene(LessonScene):
    def construct(self):
        with self.step(0):
            title = self.reg("title", TitleCard("Softmax"))
            bars = ProbabilityBars([0.33, 0.33, 0.33], labels=["cat", "dog", "fox"], zone="left")
            self.reg("bars", bars)
            self.play(Write(title), FadeIn(bars), run_time=2)

        with self.step(1):
            formula = MathTex(r"\mathrm{softmax}(z)_i = \frac{e^{z_i}}{\sum_j e^{z_j}}")
            self.reg("formula", place(formula, "right"))
            self.play(Write(formula), run_time=2)

        with self.step(2):
            self.play(self.get("bars").set_values([0.66, 0.24, 0.10]), run_time=2)

from manim import *
from lesson import *
import numpy as np


class GeneratedScene(LessonScene):
    def construct(self):
        with self.step(0):
            formula = MathTex(r"D_{KL}(P \,\|\, Q) = \sum_i p_i \log \frac{p_i}{q_i}")
            self.reg("formula", place(formula, "title"))
            p = ProbabilityBars([0.6, 0.3, 0.1], labels=["a", "b", "c"], color="blue", zone="left")
            q = ProbabilityBars(
                [0.2, 0.5, 0.3], labels=["a", "b", "c"], color="orange", zone="right"
            )
            self.reg("p_bars", p)
            self.reg("q_bars", q)
            self.play(FadeIn(p), FadeIn(q), run_time=2)
            self.play(Write(formula), run_time=1.5)

        with self.step(1):
            kl = self.reg(
                "kl",
                NumberLineValue(x_range=(0, 0.5, 0.1), value=0.40, color="yellow", zone="bottom"),
            )
            self.play(Create(kl), run_time=1.5)

        with self.step(2):
            q = self.get("q_bars")
            kl = self.get("kl")
            self.play(q.set_values([0.5, 0.35, 0.15]), kl.move_to_value(0.02), run_time=2.5)

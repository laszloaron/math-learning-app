"""Formula components: FormulaReveal, HighlightTerm."""

from manim import (
    Animation,
    Circumscribe,
    Indicate,
    MathTex,
    Mobject,
)

from lesson.components._common import ColorLike, color_of, size_of


class FormulaReveal(MathTex):
    """A MathTex split into parts that appear one by one.

        f = place(FormulaReveal(r"A\\mathbf{v}", "=", r"\\lambda\\mathbf{v}"), "main")
        self.add(self.reg("eigen_eq", f))      # on screen, all parts still hidden
        self.play(f.reveal(0))                 # A v
        self.play(f.reveal(1, 2))              # = lambda v

    The parts are the strings you pass (their LaTeX joined is the formula). Hidden parts keep
    their space, so the layout doesn't jump. hidden=False shows everything from the start.
    """

    def __init__(
        self,
        *parts: str,
        color: ColorLike = "white",
        size: str | float = "medium",
        hidden: bool = True,
    ) -> None:
        super().__init__(*parts, color=color_of(color), font_size=size_of(size))
        if hidden:
            for part in self.submobjects:
                part.set_fill(opacity=0)

    def reveal(self, *indices: int) -> Animation:
        """Fade in the parts with these indices (all parts if none are given)."""
        chosen = indices or tuple(range(len(self.submobjects)))
        for i in chosen:
            if not 0 <= i < len(self.submobjects):
                raise IndexError(
                    f"FormulaReveal has parts 0 to {len(self.submobjects) - 1}, not {i}"
                )
        group = [self.submobjects[i] for i in chosen]
        from manim import AnimationGroup

        return AnimationGroup(*(part.animate.set_fill(opacity=1) for part in group))  # pyright: ignore[reportArgumentType]


def _part(formula: MathTex, part: str | int) -> Mobject:
    if isinstance(part, int):
        if not 0 <= part < len(formula.submobjects):
            raise IndexError(
                f"the formula has parts 0 to {len(formula.submobjects) - 1}, not {part}"
            )
        return formula.submobjects[part]
    found = formula.get_part_by_tex(part)
    if found is None:
        raise ValueError(
            f"{part!r} is not a separate part of the formula; pass it as its own string to "
            "MathTex(...) or use substrings_to_isolate"
        )
    return found


def HighlightTerm(
    formula: MathTex,
    part: str | int,
    color: ColorLike = "yellow",
    mode: str = "indicate",
) -> Animation:
    """Emphasise one part of a formula; returns the animation to play.

        self.play(HighlightTerm(self.get("eigen_eq"), r"\\lambda", color="yellow"))

    part: the part's LaTeX (it must be its own string in the MathTex, or isolated with
    substrings_to_isolate) or its index. mode: "indicate" (grow and flash, then back),
    "circumscribe" (a passing outline) or "color" (recolour the part for good).
    None of them leaves a new object on screen.
    """
    target = _part(formula, part)
    shade = color_of(color)
    if mode == "indicate":
        return Indicate(target, color=shade)
    if mode == "circumscribe":
        return Circumscribe(target, color=shade)
    if mode == "color":
        return target.animate.set_color(shade)  # pyright: ignore[reportReturnType]
    raise ValueError(f"unknown mode {mode!r}; use indicate, circumscribe or color")

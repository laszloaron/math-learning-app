"""Colours, font sizes, font and background (docs/sandbox.md §7.2).

The storyboard's colour and size names are the keys of COLORS and SIZES (video-pipeline.md V2).
"""

from manim import ManimColor, MarkupText, MathTex, Tex, Text

BACKGROUND = "#0D1117"  # set by the render's config file (sandbox manim_runner), not in the scene
FONT = "Inter"  # installed in the image (fonts-inter)

# Picked for contrast on the dark background (all ≥ 4.5:1 against BACKGROUND).
COLORS: dict[str, ManimColor] = {
    "blue": ManimColor("#58A6FF"),
    "orange": ManimColor("#FF9F43"),
    "green": ManimColor("#3FB950"),
    "red": ManimColor("#FF6B6B"),
    "purple": ManimColor("#BC8CFF"),
    "yellow": ManimColor("#F2CC60"),
    "grey": ManimColor("#8B949E"),
    "white": ManimColor("#F0F6FC"),
}

SIZES: dict[str, float] = {"small": 28, "medium": 36, "large": 48}

SUBTITLE_SIZE = 26


def apply_defaults() -> None:
    """One font and the theme's white for every text and formula, medium size by default.

    These are mobject defaults, not render config (X4): resolution, renderer and background stay
    CLI flags and the config file.
    """
    for cls in (Text, MarkupText):
        cls.set_default(font=FONT, color=COLORS["white"], font_size=SIZES["medium"])
    for cls in (MathTex, Tex):
        cls.set_default(color=COLORS["white"], font_size=SIZES["medium"])

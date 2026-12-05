"""The `lesson` helper library used by generated scenes (docs/sandbox.md §7,
docs/video-pipeline.md "Helper library contract").

Generated scenes import it with `from lesson import *` (after `from manim import *`); in the image
it is importable through a `.pth` file (sandbox.md §8). Everything in `__all__` is documented in
`{{helper_api}}` (api_doc.py), so a change here changes `lesson_version`.

Importing it sets the theme's defaults for Text and MathTex (font, colour, medium size).
"""

from lesson.components import (
    FormulaReveal,
    HighlightTerm,
    MatrixTransform,
    NumberLineValue,
    ProbabilityBars,
    TitleCard,
    VectorOnAxes,
)
from lesson.layout import place
from lesson.scene import LessonScene
from lesson.theme import COLORS, SIZES, apply_defaults

__version__ = "0.1.0"

apply_defaults()

__all__ = [
    "COLORS",
    "SIZES",
    "FormulaReveal",
    "HighlightTerm",
    "LessonScene",
    "MatrixTransform",
    "NumberLineValue",
    "ProbabilityBars",
    "TitleCard",
    "VectorOnAxes",
    "place",
]

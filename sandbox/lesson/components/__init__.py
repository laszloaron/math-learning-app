"""Ready-made components for the six spec topics (docs/sandbox.md §7.4). Each one lays itself out
with place(), takes colours by their storyboard names, uses Text where TeX isn't needed, and
leaves no updaters, randomness or files behind."""

from lesson.components.cards import TitleCard
from lesson.components.charts import ProbabilityBars
from lesson.components.coordinates import MatrixTransform, NumberLineValue, VectorOnAxes
from lesson.components.formulas import FormulaReveal, HighlightTerm

__all__ = [
    "FormulaReveal",
    "HighlightTerm",
    "MatrixTransform",
    "NumberLineValue",
    "ProbabilityBars",
    "TitleCard",
    "VectorOnAxes",
]

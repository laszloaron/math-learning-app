"""Helpers shared by the components: colour and size names, number formatting, Text labels."""

from manim import ManimColor, Text

from lesson.theme import COLORS, SIZES

ColorLike = str | ManimColor


def color_of(color: ColorLike) -> ManimColor:
    """A storyboard colour name ("blue", ...) or a ManimColor."""
    if isinstance(color, ManimColor):
        return color
    if color in COLORS:
        return COLORS[color]
    raise ValueError(f"unknown color {color!r}; use one of {', '.join(COLORS)}")


def size_of(size: str | float) -> float:
    """A storyboard size name ("small", "medium", "large") or a font size."""
    if isinstance(size, int | float):
        return float(size)
    if size in SIZES:
        return SIZES[size]
    raise ValueError(f"unknown size {size!r}; use one of {', '.join(SIZES)}")


def number_text(value: float, decimals: int = 2) -> str:
    """2 -> "2", 2.5 -> "2.5", 0.123 -> "0.12" (no TeX: numbers on axes are Text)."""
    rounded = round(float(value), decimals)
    if rounded == int(rounded):
        return str(int(rounded))
    return f"{rounded:.{decimals}f}".rstrip("0")


def label_text(text: str, color: ColorLike = "white", size: str | float = "small") -> Text:
    return Text(text, color=color_of(color), font_size=size_of(size))

"""Hand-written sample outputs for the fakes: a lesson that passes the explanation checks."""

FILLER = (
    "The dot product measures how much two vectors point in the same direction, and it is "
    "the building block of projections, similarity scores and linear layers. "
)


def refresh_lesson(*, drop: str | None = None, bad_formula: bool = False) -> str:
    """A `refresh` lesson (4 sections, ~400 words, one display formula)."""
    formula = r"$$a \cdot b = \sum_{i=1}^{n} a_i b_i$$"
    if bad_formula:
        formula = r"$$a \cdot b = \sum_{i=1}^{n a_i b_i$$"
    sections = {
        "Key Idea": FILLER * 6,
        "Formulas": f"{formula}\n\n" + FILLER * 5,
        "Example": "For $a = (1, 2)$ and $b = (3, 4)$ the result is $11$. " + FILLER * 5,
        "Common Pitfalls": FILLER * 5,
    }
    parts = [f"## {name}\n\n{body}" for name, body in sections.items() if name != drop]
    return "\n\n".join(parts) + "\n"

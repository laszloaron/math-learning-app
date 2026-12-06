"""Learner numbers and the tolerance rule (docs/test-pipeline.md §5).

Accepts `0.5`, `.5`, `0,5`, `-1e-3` and simple fractions like `1/2` or `-3/4`. Anything else is
unparseable and counts as wrong.
"""

import math
import re

_NUMBER = re.compile(r"^[+-]?(\d+([.,]\d*)?|[.,]\d+)([eE][+-]?\d+)?$")
_FRACTION = re.compile(r"^([+-]?\d+)\s*/\s*([+-]?\d+)$")
REL_TOL = 1e-6


def parse_number(text: str | None) -> float | None:
    if text is None:
        return None
    value = text.strip().replace(" ", "").replace("\u2212", "-")  # the Unicode minus sign
    if not value:
        return None
    if _NUMBER.match(value):
        number = float(value.replace(",", "."))
        return number if math.isfinite(number) else None
    fraction = _FRACTION.match(value)
    if fraction:
        denominator = int(fraction.group(2))
        if denominator == 0:
            return None
        return int(fraction.group(1)) / denominator
    return None


def abs_tol_for(decimals: int) -> float:
    """`abs_tol = 10^-decimals`: allows for rounding differences."""
    return 10.0 ** (-decimals)


def is_close(value: float, key: float, abs_tol: float, rel_tol: float = REL_TOL) -> bool:
    return abs(value - key) <= max(abs_tol, rel_tol * abs(key))


def format_key(value: float, decimals: int | None) -> str:
    """The numerical key as shown on the result page, rounded as the stem says."""
    if decimals is None:
        return repr(value)
    return f"{value:.{decimals}f}"

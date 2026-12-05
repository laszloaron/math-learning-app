"""Zones in scene units, `place()`, and bounding boxes (docs/sandbox.md §7.2).

The frame is 16:9 in scene units (about 14.22 × 8, Manim's default), the same at 480p and 720p,
so a layout that fits in the draft fits in the final render. y runs from the top (+4) down.

    y  3.6 ┌──────────────── title ────────────────┐  (0.9 high)
       2.7 └───────────────────────────────────────┘
       2.6 ┌──────── left ───────┬────── right ────┐
           │                     │                 │  main = left + right
      -1.8 └─────────────────────┴─────────────────┘
      -1.9 ┌─────────────── bottom ────────────────┐  (0.7 high)
      -2.6 ├────────────── subtitles ──────────────┤  (1.0 high, the library's only)
      -3.6 └───────────────────────────────────────┘
    x     -6.71                                  6.71   (0.4 margin on every side)
"""

from dataclasses import dataclass

import numpy as np
from manim import Mobject, VMobject, config

from lesson.errors import LessonCheckError

MARGIN = 0.4  # safe-area margin on every side of the frame
ZONE_PADDING = 0.1  # place() keeps this far from a zone's edges
MIN_SCALE = 0.5  # below this, text gets unreadable: split the content instead
STROKE_TO_UNITS = 0.01  # Cairo draws a stroke of width w as w * 0.01 scene units wide


@dataclass(frozen=True)
class Box:
    """An axis-aligned box in scene units."""

    left: float
    right: float
    bottom: float
    top: float

    @property
    def width(self) -> float:
        return self.right - self.left

    @property
    def height(self) -> float:
        return self.top - self.bottom

    @property
    def center(self) -> np.ndarray:
        return np.array([(self.left + self.right) / 2, (self.bottom + self.top) / 2, 0.0])

    def overlap(self, other: Box) -> tuple[float, float]:
        """Width and height of the intersection (≤ 0 when they don't intersect)."""
        return (
            min(self.right, other.right) - max(self.left, other.left),
            min(self.top, other.top) - max(self.bottom, other.bottom),
        )


def _frame() -> tuple[float, float]:
    return config.frame_width / 2, config.frame_height / 2


def safe_area() -> Box:
    half_w, half_h = _frame()
    return Box(-half_w + MARGIN, half_w - MARGIN, -half_h + MARGIN, half_h - MARGIN)


def subtitle_band() -> Box:
    safe = safe_area()
    return Box(safe.left, safe.right, safe.bottom, safe.bottom + 1.0)


def zones() -> dict[str, Box]:
    safe = safe_area()
    band = subtitle_band()
    title = Box(safe.left, safe.right, safe.top - 0.9, safe.top)
    bottom = Box(safe.left, safe.right, band.top + 0.0, band.top + 0.7)
    main = Box(safe.left, safe.right, bottom.top + 0.1, title.bottom - 0.1)
    gutter = 0.15
    return {
        "title": title,
        "main": main,
        "left": Box(main.left, -gutter, main.bottom, main.top),
        "right": Box(gutter, main.right, main.bottom, main.top),
        "bottom": bottom,
    }


ZONE_NAMES = ("title", "main", "left", "right", "bottom")
ALIGNS = (
    "center",
    "left",
    "right",
    "top",
    "bottom",
    "top_left",
    "top_right",
    "bottom_left",
    "bottom_right",
)


def bounding_box(mob: Mobject) -> Box | None:
    """The drawn extent of `mob` and its family, including half the stroke width.

    None if nothing in it has points (an empty group)."""
    lows: list[np.ndarray] = []
    highs: list[np.ndarray] = []
    for part in mob.get_family():
        points = np.asarray(part.points)
        if len(points) == 0:
            continue
        pad = 0.0
        if isinstance(part, VMobject) and float(np.max(part.get_stroke_opacity())) > 0:
            pad = part.get_stroke_width() * STROKE_TO_UNITS / 2
        lows.append(points[:, :2].min(axis=0) - pad)
        highs.append(points[:, :2].max(axis=0) + pad)
    if not lows:
        return None
    low = np.min(lows, axis=0)
    high = np.max(highs, axis=0)
    return Box(float(low[0]), float(high[0]), float(low[1]), float(high[1]))


def place(mob: Mobject, zone: str = "main", align: str = "center") -> Mobject:
    """Fit `mob` into a zone and position it there; returns `mob`.

    zone: "title", "main", "left", "right" or "bottom". align: "center", "left", "right", "top",
    "bottom", "top_left", "top_right", "bottom_left" or "bottom_right" (inside the zone).
    The object is scaled down to fit, never up. If it would need a scale below 0.5, place()
    raises a layout error: split the content or make it smaller instead.
    """
    all_zones = zones()
    if zone not in all_zones:
        raise LessonCheckError(
            "layout", f"unknown zone {zone!r}; use one of {', '.join(ZONE_NAMES)}"
        )
    if align not in ALIGNS:
        raise LessonCheckError("layout", f"unknown align {align!r}; use one of {', '.join(ALIGNS)}")
    box = bounding_box(mob)
    if box is None:
        raise LessonCheckError("layout", f"place(): the {type(mob).__name__} is empty")
    target = all_zones[zone]
    room_w = target.width - 2 * ZONE_PADDING
    room_h = target.height - 2 * ZONE_PADDING
    scale = min(
        1.0,
        room_w / box.width if box.width > 0 else 1.0,
        room_h / box.height if box.height > 0 else 1.0,
    )
    if scale < MIN_SCALE:
        raise LessonCheckError(
            "layout",
            f"a {type(mob).__name__} of {box.width:.1f} × {box.height:.1f} does not fit the "
            f"{zone!r} zone ({target.width:.1f} × {target.height:.1f}) at a readable size; "
            "split it or make it smaller",
        )
    if scale < 1.0:
        mob.scale(scale)
        box = bounding_box(mob)
        assert box is not None

    x, y = float(target.center[0]), float(target.center[1])
    if "left" in align:
        x = target.left + ZONE_PADDING + box.width / 2
    elif "right" in align:
        x = target.right - ZONE_PADDING - box.width / 2
    if "top" in align:
        y = target.top - ZONE_PADDING - box.height / 2
    elif "bottom" in align:
        y = target.bottom + ZONE_PADDING + box.height / 2
    mob.shift(np.array([x, y, 0.0]) - box.center)
    return mob

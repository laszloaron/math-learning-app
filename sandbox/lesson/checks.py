"""The per-step checks of `with self.step(k):` (docs/sandbox.md §7.3, video-pipeline.md
"Helper library contract"). Pure functions over mobjects: testable without rendering.

Messages follow the V4 error-report examples: they name the storyboard ids, the side, the
coordinate and the limit, so the fix prompt can point at the exact object.
"""

from collections.abc import Collection, Mapping

from manim import Mobject

from lesson.errors import LessonCheckError
from lesson.layout import Box, bounding_box, safe_area, subtitle_band
from lesson.storyboard import TEXT_KINDS

TIMING_TOLERANCE_S = 0.25
EDGE_TOLERANCE = 0.01  # scene units; float noise of positioning
OVERLAP_TOLERANCE = 0.05  # two boxes overlap only if they share more than this in x and in y
UNBOUNDED_KINDS = frozenset({"number_plane"})


def _ids(ids: Collection[str]) -> str:
    return "{" + ", ".join(sorted(ids)) + "}" if ids else "{}"


def check_timing(step: int, elapsed_s: float, duration_s: float) -> None:
    if elapsed_s > duration_s + TIMING_TOLERANCE_S:
        raise LessonCheckError(
            "timing",
            f"step {step} animations take {elapsed_s:.1f} s; the step lasts {duration_s:.1f} s",
            step=step,
        )


def check_state(
    step: int | None,
    registered: Mapping[str, Mobject],
    expected: Collection[str],
    on_screen: Collection[int],
) -> None:
    """Registered ids = the computed state; every registered mobject is in the scene.

    `step` None means the start state (before step 0). `on_screen` holds `id()`s of the scene's
    mobject family. A group counts as on screen when all its parts are: animating a part of a
    registered group (bars.set_values, eq.reveal) makes Manim's Scene.add split the group into
    its parts in the scene's list, while all of them are still drawn."""
    when = "in the start state" if step is None else f"after step {step}"
    if set(registered) != set(expected):
        missing = sorted(set(expected) - set(registered))
        extra = sorted(set(registered) - set(expected))
        hints: list[str] = []
        if missing:
            hints.append(f"missing: {', '.join(missing)} (register with self.reg)")
        if extra:
            hints.append(f"not expected: {', '.join(extra)} (remove with self.unreg)")
        raise LessonCheckError(
            "state",
            f"{when} registered {_ids(registered)}; the storyboard expects {_ids(expected)}; "
            + "; ".join(hints),
            step=step,
            ids=missing + extra,
        )
    for obj_id, mob in registered.items():
        if not shown(mob, on_screen):
            raise LessonCheckError(
                "state",
                f"{when} {obj_id!r} is registered but not on screen; add or animate it in, "
                "and use self.replace(id, new) instead of ReplacementTransform on a registered "
                "object",
                step=step,
                ids=[obj_id],
            )


def _outside(obj_id: str, kind: str, box: Box, safe: Box, band: Box) -> str | None:
    label = f"{obj_id!r} ({kind})"
    if box.left < safe.left - EDGE_TOLERANCE:
        return (
            f"{label} leaves the safe area on the left (x = {box.left:.2f}, limit {safe.left:.2f})"
        )
    if box.right > safe.right + EDGE_TOLERANCE:
        return (
            f"{label} leaves the safe area on the right (x = {box.right:.2f}, "
            f"limit {safe.right:.2f})"
        )
    if box.top > safe.top + EDGE_TOLERANCE:
        return f"{label} leaves the safe area at the top (y = {box.top:.2f}, limit {safe.top:.2f})"
    if box.bottom < band.top - EDGE_TOLERANCE:
        return (
            f"{label} enters the subtitle band at the bottom (y = {box.bottom:.2f}, "
            f"limit {band.top:.2f})"
        )
    return None


def check_layout(
    step: int | None, registered: Mapping[str, Mobject], kinds: Mapping[str, str]
) -> None:
    """Inside the safe area and above the subtitle band; no two texts/formulas overlap.

    A number_plane is a background grid: a matrix transform always stretches it past the frame,
    which clips it, so it is not bounds-checked (the subtitle band has an opaque backdrop)."""
    safe, band = safe_area(), subtitle_band()
    boxes: dict[str, Box] = {}
    for obj_id, mob in registered.items():
        box = bounding_box(mob)
        if box is None:
            continue
        boxes[obj_id] = box
        if kinds.get(obj_id) in UNBOUNDED_KINDS:
            continue
        problem = _outside(obj_id, kinds.get(obj_id, "object"), box, safe, band)
        if problem:
            raise LessonCheckError("layout", problem, step=step, ids=[obj_id])

    texts = sorted(i for i in boxes if kinds.get(i) in TEXT_KINDS)
    for n, first in enumerate(texts):
        for second in texts[n + 1 :]:
            width, height = boxes[first].overlap(boxes[second])
            if width > OVERLAP_TOLERANCE and height > OVERLAP_TOLERANCE:
                raise LessonCheckError(
                    "layout",
                    f"{first!r} ({kinds[first]}) overlaps {second!r} ({kinds[second]})",
                    step=step,
                    ids=[first, second],
                )


def shown(mob: Mobject, on_screen: Collection[int]) -> bool:
    """`mob` is in the scene, itself or through all of its leaf parts."""
    if id(mob) in on_screen:
        return True
    return all(id(part) in on_screen for part in mob.get_family() if not part.submobjects)


def family_ids(mobjects: Collection[Mobject]) -> set[int]:
    """`id()`s of every mobject in the scene, submobjects included."""
    found: set[int] = set()
    for mob in mobjects:
        found.update(id(part) for part in mob.get_family())
    return found

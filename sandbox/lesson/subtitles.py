"""The subtitle band: line breaking with the real font, and the subtitle mobject (docs/sandbox.md
§7.3). `Text(..., width=...)` scales a line, it doesn't wrap it, so lines are broken here at word
boundaries, measured with the font that draws them. Nothing is shortened.
"""

import numpy as np
from manim import DOWN, Rectangle, Text, VGroup, config

from lesson.layout import Box, subtitle_band
from lesson.theme import BACKGROUND, COLORS, FONT, SUBTITLE_SIZE

MAX_LINES = 2
SMALLER_SIZES = (SUBTITLE_SIZE, 22, 19)
LINE_GAP = 0.08
PADDING = 0.08
SUBTITLE_Z = 1000  # above everything the scene draws


def _text(line: str, size: float) -> Text:
    return Text(line, font=FONT, font_size=size, color=COLORS["white"])


def break_lines(words: list[str], size: float, max_width: float) -> list[str]:
    """Greedy: as many words per line as fit `max_width` (a lone over-long word gets a line)."""
    lines: list[str] = []
    current: list[str] = []
    for word in words:
        candidate = " ".join([*current, word])
        if current and _text(candidate, size).width > max_width:
            lines.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
    if current:
        lines.append(" ".join(current))
    return lines


def make_subtitle(narration: str, band: Box | None = None) -> VGroup:
    """At most 2 centred lines inside the band, on an opaque backdrop from the band's top to the
    frame's bottom edge; a smaller size if 2 lines at the normal size are not enough; as a last
    resort the lines are scaled down to the band. Returns VGroup(backdrop, lines)."""
    band = band or subtitle_band()
    words = narration.split()
    max_width = band.width - 2 * PADDING
    lines: list[str] = []
    size = SMALLER_SIZES[0]
    for size in SMALLER_SIZES:
        lines = break_lines(words, size, max_width)
        if len(lines) <= MAX_LINES:
            break
    # An opaque backdrop over the whole band: a background grid (number_plane) may reach into it.
    backdrop = Rectangle(
        width=band.width + 2 * (config.frame_width / 2 - band.right),
        height=band.height + (band.bottom + config.frame_height / 2),
        fill_color=BACKGROUND,
        fill_opacity=1,
        stroke_width=0,
    )
    backdrop.move_to(np.array([0.0, (band.top - config.frame_height / 2) / 2, 0.0]))
    lines_group = VGroup(*(_text(line, size) for line in lines))
    if len(lines_group) > 0:
        lines_group.arrange(DOWN, buff=LINE_GAP)
        room_w, room_h = max_width, band.height - 2 * PADDING
        scale = min(1.0, room_w / lines_group.width, room_h / lines_group.height)
        if scale < 1.0:
            lines_group.scale(scale)
        lines_group.move_to(band.center)
    group = VGroup(backdrop, lines_group)
    group.set_z_index(SUBTITLE_Z)
    return group

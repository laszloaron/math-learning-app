"""Video files with PyAV: decode completely, measure size and duration (docs/sandbox.md §6.1
step 6, §9 assembly). Durations are measured from the decoded presentation timestamps, as the
Manim skill's video_inspection.py does, not from container metadata.

Cutting step-end frames (§6.1 step 7) is for V5, which is not in v1, so it isn't built.
"""

from dataclasses import dataclass
from pathlib import Path

import av


class InvalidVideo(Exception):
    pass


@dataclass(frozen=True)
class VideoInfo:
    width: int
    height: int
    duration_s: float
    frames: int


def probe(path: Path) -> VideoInfo:
    """Decode every frame; the duration is from the first frame's start to the last one's end."""
    try:
        with av.open(str(path)) as container:
            if not container.streams.video:
                raise InvalidVideo("no video stream")
            stream = container.streams.video[0]
            rate = stream.average_rate or stream.guessed_rate
            frame_time = 1 / float(rate) if rate else 0.0
            first: float | None = None
            last: float | None = None
            count = 0
            width = height = 0
            for frame in container.decode(stream):
                count += 1
                width, height = frame.width, frame.height
                if frame.pts is None or frame.time_base is None:
                    continue
                t = float(frame.pts * frame.time_base)
                first = t if first is None else min(first, t)
                last = t if last is None else max(last, t)
    except InvalidVideo:
        raise
    except (av.error.FFmpegError, OSError) as exc:  # pyright: ignore[reportAttributeAccessIssue]
        raise InvalidVideo(f"it does not decode ({exc})") from exc
    if count == 0 or first is None or last is None:
        raise InvalidVideo("it has no frames")
    return VideoInfo(width, height, round(last - first + frame_time, 3), count)


EXPECTED_SIZE = {"draft": (854, 480), "final": (1280, 720)}
DURATION_TOLERANCE_S = 0.5


def verify(path: Path, quality: str, expected_duration_s: float) -> VideoInfo:
    """§6.1 step 6: decodes completely, has the quality's size, and lasts what the scene played
    (± 0.5 s)."""
    info = probe(path)
    want_w, want_h = EXPECTED_SIZE[quality]
    if (info.width, info.height) != (want_w, want_h):
        raise InvalidVideo(f"size {info.width}×{info.height}, expected {want_w}×{want_h}")
    if abs(info.duration_s - expected_duration_s) > DURATION_TOLERANCE_S:
        raise InvalidVideo(
            f"it lasts {info.duration_s:.2f} s; the scene played {expected_duration_s:.2f} s"
        )
    return info

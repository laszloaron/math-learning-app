"""/video/assemble: join the final scene renders into one video (docs/sandbox.md §3, §9).

The scenes come from the same render settings, so ffmpeg's concat demuxer joins them without
re-encoding (`-c copy`). Each scene's .srt is shifted by the scenes before it, using their
*measured* durations (PyAV), not the planned ones. The files get our names (scene_00.mp4, ...);
the uploaded names never reach a command line or the concat list.
"""

import asyncio
import base64
import datetime
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

import srt

from sandbox import media, procs
from sandbox.schemas import AssembleResponse

TIMEOUT_S = 120
MAX_SCENE_BYTES = 30 * 1024 * 1024

LIMITS = procs.Limits(
    wall_s=TIMEOUT_S,
    cpu_s=TIMEOUT_S + 10,
    address_space_mb=2048,
    nproc=64,
    file_size_mb=500,
)


@dataclass(frozen=True)
class ScenePart:
    video: bytes
    srt: str | None


def merge_srt(parts: list[str | None], durations: list[float]) -> str:
    """One subtitle file: each part shifted by the measured durations of the parts before it."""
    merged: list[srt.Subtitle] = []
    offset = 0.0
    for text, duration in zip(parts, durations, strict=True):
        shift = datetime.timedelta(seconds=offset)
        for sub in srt.parse(text or ""):
            merged.append(
                srt.Subtitle(
                    index=len(merged) + 1,
                    start=sub.start + shift,
                    end=sub.end + shift,
                    content=sub.content,
                )
            )
        offset += duration
    return srt.compose(merged, reindex=False)


def _concat_command(run_dir: Path) -> list[str]:
    return [
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-f",
        "concat",
        "-i",
        str(run_dir / "list.txt"),
        "-c",
        "copy",
        "-movflags",
        "+faststart",
        str(run_dir / "video.mp4"),
    ]


async def assemble(
    scenes: list[ScenePart],
    is_disconnected: procs.DisconnectCheck | None = None,
) -> AssembleResponse:
    run_dir = Path(tempfile.mkdtemp(prefix="asm-", dir=tempfile.gettempdir()))
    try:
        names: list[str] = []
        infos: list[media.VideoInfo] = []
        for i, scene in enumerate(scenes):
            name = f"scene_{i:02d}.mp4"
            path = run_dir / name
            path.write_bytes(scene.video)
            try:
                infos.append(await asyncio.to_thread(media.probe, path))
            except media.InvalidVideo as exc:
                return AssembleResponse(ok=False, error=f"scene {i} is not a valid video: {exc}")
            names.append(name)
        sizes = {(info.width, info.height) for info in infos}
        if len(sizes) != 1:
            listed = ", ".join(f"{w}×{h}" for w, h in sorted(sizes))
            return AssembleResponse(ok=False, error=f"the scenes have different sizes: {listed}")

        (run_dir / "list.txt").write_text(
            "".join(f"file '{name}'\n" for name in names), encoding="utf-8"
        )
        result = await procs.run_child(
            _concat_command(run_dir),
            cwd=run_dir,
            env=procs.base_env(run_dir),
            limits=LIMITS,
            is_disconnected=is_disconnected,
        )
        if result.timed_out:
            return AssembleResponse(ok=False, error=f"ffmpeg did not finish in {TIMEOUT_S} s")
        if result.exit_code != 0:
            tail = (result.stderr.strip().splitlines() or ["no output"])[-1][:500]
            return AssembleResponse(ok=False, error=f"ffmpeg failed: {tail}")
        out = run_dir / "video.mp4"
        try:
            final = await asyncio.to_thread(media.probe, out)
        except media.InvalidVideo as exc:
            return AssembleResponse(ok=False, error=f"the joined video is invalid: {exc}")
        return AssembleResponse(
            ok=True,
            video_b64=base64.b64encode(out.read_bytes()).decode("ascii"),
            srt=merge_srt([s.srt for s in scenes], [info.duration_s for info in infos]),
            duration_s=final.duration_s,
        )
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)

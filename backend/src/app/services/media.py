"""`MediaStore` (docs/backend.md §3.6): files on the media volume under `videos/<video_id>/`.
Only the backend mounts it; the database stores paths relative to the volume.

Delete order: the caller commits the row deletion first, then removes the folder, so a crash in
between leaves an orphan folder (swept at startup), never a row pointing to a missing file.
"""

import asyncio
import shutil
from pathlib import Path


class MediaStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def ensure(self) -> None:
        (self.root / "videos").mkdir(parents=True, exist_ok=True)

    def video_dir(self, video_id: int) -> Path:
        return self.root / "videos" / str(int(video_id))

    def path(self, relative: str) -> Path:
        """The absolute path of a stored relative path; refuses paths outside the volume."""
        full = (self.root / relative).resolve()
        if not full.is_relative_to(self.root.resolve()):
            raise ValueError("path outside the media volume")
        return full

    def relative(self, video_id: int, name: str) -> str:
        return f"videos/{int(video_id)}/{name}"

    async def write_file(self, video_id: int, name: str, data: bytes) -> str:
        relative = self.relative(video_id, name)
        target = self.path(relative)

        def write() -> None:
            target.parent.mkdir(parents=True, exist_ok=True)
            partial = target.with_name(target.name + ".part")
            partial.write_bytes(data)
            partial.replace(target)  # atomic: a reader never sees half a file

        await asyncio.to_thread(write)
        return relative

    async def read_file(self, relative: str) -> bytes:
        return await asyncio.to_thread(self.path(relative).read_bytes)

    async def delete_video_dir(self, video_id: int) -> None:
        await asyncio.to_thread(shutil.rmtree, self.video_dir(video_id), True)

    async def sweep_orphans(self, existing_ids: set[int]) -> int:
        """Startup: remove folders whose video ID has no row (§3.6)."""

        def sweep() -> int:
            removed = 0
            base = self.root / "videos"
            if not base.is_dir():
                return 0
            for child in base.iterdir():
                if not child.is_dir():
                    continue
                if not child.name.isdigit() or int(child.name) not in existing_ids:
                    shutil.rmtree(child, ignore_errors=True)
                    removed += 1
            return removed

        return await asyncio.to_thread(sweep)

"""`GET /media/videos/{id}/{name}` (architecture.md §6 "Files"; backend.md §3.6).

Not a static folder: every file goes through the ownership check (B10, 404 for another learner's
video). `FileResponse` answers HTTP Range requests, so the player can seek (US-21).
"""

from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse

from app.api.deps import Container, CurrentUser, current_user
from app.domain.errors import NotFound

router = APIRouter(prefix="/media", tags=["media"], dependencies=[Depends(current_user)])

MEDIA_TYPES = {"video.mp4": "video/mp4", "subtitles.srt": "application/x-subrip"}


@router.get("/videos/{video_id}/{name}", response_class=FileResponse)
async def video_file(
    video_id: int,
    name: Literal["video.mp4", "subtitles.srt"],
    user: CurrentUser,
    container: Container,
) -> FileResponse:
    relative = await container.videos.media_path(user.id, video_id, name)
    path = container.media.path(relative)
    if not path.is_file():
        raise NotFound("No such file.")
    return FileResponse(
        path,
        media_type=MEDIA_TYPES[name],
        filename=f"video-{video_id}{path.suffix}",
        content_disposition_type="inline",
        headers={"Cache-Control": "private, max-age=3600"},
    )

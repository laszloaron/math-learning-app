"""`GET /api/health` (architecture.md §6): the backend is up, and whether the sandbox answers.
No session needed; it reveals nothing about learners."""

from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter(tags=["health"])


class Health(BaseModel):
    status: str
    sandbox: bool | None = None  # None: not checked (the container isn't built yet)


@router.get("/health")
async def get_health(request: Request) -> Health:
    container = getattr(request.app.state, "container", None)
    if container is None:
        return Health(status="ok")
    return Health(status="ok", sandbox=await container.sandbox.health())

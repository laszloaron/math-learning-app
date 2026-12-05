"""`GET /api/health` (docs/architecture.md §6).

Stub: the real version also reports whether the sandbox is reachable (implementation-plan 4.1).
"""

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["health"])


class Health(BaseModel):
    status: str


@router.get("/health")
async def get_health() -> Health:
    return Health(status="ok")

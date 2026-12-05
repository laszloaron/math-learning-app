"""Sandbox API (docs/sandbox.md §3).

Chassis only: `GET /health` without the queue lengths. The endpoints, queues (X8) and the
process runner are built in implementation-plan step 3.
"""

from importlib.metadata import PackageNotFoundError, version

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="Sandbox", version="0.1.0")


def _manim_version() -> str:
    try:
        return version("manim")
    except PackageNotFoundError:
        return "missing"


class Health(BaseModel):
    status: str
    manim_version: str


@app.get("/health")
async def get_health() -> Health:
    return Health(status="ok", manim_version=_manim_version())

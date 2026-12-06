"""`GET /api/events` (architecture.md §6 "Live status"): one SSE stream per browser tab with only
the learner's own events. Events carry IDs, not data; the client refetches the resource.
Caddy proxies it with `flush_interval -1` (frontend Caddyfile)."""

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends
from sse_starlette import EventSourceResponse, ServerSentEvent

from app.api.deps import Container, CurrentUser, current_user

router = APIRouter(tags=["events"], dependencies=[Depends(current_user)])

PING_S = 15  # keeps proxies from closing an idle stream


@router.get("/events", response_class=EventSourceResponse)
async def events(user: CurrentUser, container: Container) -> EventSourceResponse:
    bus = container.bus

    async def stream() -> AsyncIterator[ServerSentEvent]:
        async for event in bus.subscribe(user.id):
            yield ServerSentEvent(data=json.dumps(event.public()), event="message")

    return EventSourceResponse(stream(), ping=PING_S)

"""`/api/auth` (architecture.md §6; backend.md §3.0; US-01, US-40). Mounted without the
session dependency; `GET /me` takes the user itself."""

from fastapi import APIRouter, Request, Response, status

from app.api.deps import (
    SESSION_COOKIE,
    Container,
    CurrentUser,
    clear_session_cookie,
    set_session_cookie,
)
from app.api.schemas.account import InviteCheckOut, LoginIn, MeOut, RegisterIn

router = APIRouter(prefix="/auth", tags=["auth"])


def client_ip(request: Request) -> str | None:
    """Caddy sets `X-Forwarded-For` to the real client (it doesn't trust an incoming one), and the
    backend is reachable only through Caddy in production (architecture.md §2)."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip() or None
    return request.client.host if request.client else None


@router.get("/invites/{code}")
async def check_invite(code: str, container: Container) -> InviteCheckOut:
    """404 for an unknown, expired or used code (the same message for all three)."""
    await container.auth.check_invite(code)
    return InviteCheckOut(valid=True)


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(body: RegisterIn, response: Response, container: Container) -> MeOut:
    session = await container.auth.register(body.invite_code, body.username, body.password)
    set_session_cookie(response, container, session.token)
    return MeOut.of(session.user)


@router.post("/login")
async def login(body: LoginIn, request: Request, response: Response, container: Container) -> MeOut:
    session = await container.auth.login(body.username, body.password, client_ip(request))
    set_session_cookie(response, container, session.token)
    return MeOut.of(session.user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, response: Response, container: Container) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        await container.auth.logout(token)
    clear_session_cookie(response, container)


@router.get("/me")
async def me(user: CurrentUser) -> MeOut:
    return MeOut.of(user)

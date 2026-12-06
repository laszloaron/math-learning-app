"""Router dependencies (docs/backend.md §6.7): the container from `app.state`, and
`current_user` from the session cookie. Every router except `auth` and `health` is mounted with
`dependencies=[Depends(current_user)]`, so a new endpoint can't forget it; handlers that need the
user take `CurrentUser` (FastAPI runs the dependency once per request).
"""

from typing import Annotated

from fastapi import Depends, Request, Response

from app.container import AppContainer
from app.db.models import User

SESSION_COOKIE = "session"
# The server-side expiry slides with use (§3.0); the cookie itself lives long (browsers cap at
# 400 days), so an active session is not dropped by the browser after the first 30 days.
COOKIE_MAX_AGE_S = 400 * 24 * 3600


def get_container(request: Request) -> AppContainer:
    return request.app.state.container


Container = Annotated[AppContainer, Depends(get_container)]


async def current_user(request: Request, container: Container) -> User:
    """401 (`NotAuthenticated`) without a valid session."""
    return await container.auth.user_for_token(request.cookies.get(SESSION_COOKIE))


CurrentUser = Annotated[User, Depends(current_user)]


def set_session_cookie(response: Response, container: AppContainer, token: str) -> None:
    """§3.0: HttpOnly, SameSite=Strict, Path=/, Secure except in development."""
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=COOKIE_MAX_AGE_S,
        httponly=True,
        secure=container.settings.session_cookie_secure,
        samesite="strict",
        path="/",
    )


def clear_session_cookie(response: Response, container: AppContainer) -> None:
    response.delete_cookie(
        SESSION_COOKIE,
        httponly=True,
        secure=container.settings.session_cookie_secure,
        samesite="strict",
        path="/",
    )

"""Secrets (backend.md B13, §8): no API key, password, session token or invite code appears in
any response or log line, and none is stored in plain form."""

import logging
import sys

import httpx
import pytest
from sqlalchemy import select

from app.container import AppContainer
from app.db.models import AuthSession, Invite, User, UserApiKey
from app.logs import HIDDEN, AppFormatter, configure_app_logging, install_log_filters
from tests.conftest import PASSWORD
from tests.fakes import TEST_KEY


async def test_secrets_never_leave_or_stay_plain(
    client: httpx.AsyncClient, container: AppContainer, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    _, code = await container.auth.create_invite()
    seen: list[str] = []

    async def call(method: str, url: str, **kwargs: object) -> httpx.Response:
        response = await client.request(method, url, **kwargs)  # pyright: ignore[reportArgumentType]
        seen.append(response.text)
        seen.append(str(dict(response.headers)))
        return response

    await call("GET", f"/api/auth/invites/{code}")
    register = await call(
        "POST",
        "/api/auth/register",
        json={"invite_code": code, "username": "alice", "password": PASSWORD},
    )
    assert register.status_code == 201
    token = client.cookies.get("session")
    assert token
    await call("PUT", "/api/me/api-key", json={"provider": "openai", "key": TEST_KEY})
    await call("GET", "/api/me/settings")
    await call("POST", "/api/auth/login", json={"username": "alice", "password": "wrong!"})
    await call("PUT", "/api/me/api-key", json={"provider": "openai", "key": "x" * 600})

    # The Set-Cookie header carries the token by design; every other text must not.
    bodies = "\n".join(seen[0::2])
    # The test's own HTTP client logs its request URLs; only the app's logs count here.
    logs = "\n".join(r.getMessage() for r in caplog.records if not r.name.startswith("httpx"))
    for secret in (TEST_KEY, PASSWORD, code, token):
        assert secret not in bodies, "a secret in a response body"
        assert secret not in logs, "a secret in the logs"

    async with container.uow.read() as r:
        user = await r.session.scalar(select(User))
        key = await r.session.scalar(select(UserApiKey))
        session = await r.session.scalar(select(AuthSession))
        invite = await r.session.scalar(select(Invite))
    assert user is not None and user.password_hash.startswith("$argon2id$")
    assert key is not None and TEST_KEY.encode() not in key.key_encrypted
    assert key.key_last4 == TEST_KEY[-4:]
    assert session is not None and session.token_hash != token
    assert invite is not None and invite.code_hash != code


def test_access_log_redacts_the_invite_code() -> None:
    install_log_filters()
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("1.2.3.4:5", "GET", "/api/auth/invites/SECRETCODE123", "1.1", 200),
        None,
    )
    assert logging.getLogger("uvicorn.access").filter(record)
    assert "SECRETCODE123" not in record.getMessage()
    assert "/api/auth/invites/***" in record.getMessage()


def _failing_record(content: str = "my secret homework") -> logging.LogRecord:
    # The content arrives as data, as in the app: a traceback shows source lines, not values.
    try:
        try:
            raise ValueError(f"learner wrote: {content}")
        except ValueError as inner:
            raise RuntimeError(f"wrapped: {content}") from inner
    except RuntimeError:
        return logging.LogRecord(
            "app.x", logging.ERROR, __file__, 1, "job 7 failed", (), sys.exc_info()
        )


def test_tracebacks_hide_exception_messages_outside_development() -> None:
    record = _failing_record()
    text = AppFormatter(show_exception_messages=False).format(record)
    assert "my secret homework" not in text
    assert "job 7 failed" in text and "_failing_record" in text  # message and frames stay
    assert f"builtins.ValueError {HIDDEN}" in text and f"builtins.RuntimeError {HIDDEN}" in text
    dev = AppFormatter(show_exception_messages=True).format(_failing_record())
    assert "my secret homework" in dev


def test_app_logging_is_configured_once() -> None:
    configure_app_logging(show_exception_messages=False)
    configure_app_logging(show_exception_messages=False)
    logger = logging.getLogger("app")
    assert logger.level == logging.INFO
    assert len([h for h in logger.handlers if isinstance(h.formatter, AppFormatter)]) == 1

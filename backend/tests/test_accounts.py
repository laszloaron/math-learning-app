"""Accounts (backend.md §3.0, §8): an invite is used once (also under a race), an expired
invite, login throttling, password reset ends sessions, account deletion removes everything,
the daily cleanup."""

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.container import AppContainer
from app.db.models import AuthSession, Invite, Topic, User, utcnow
from app.domain.errors import NotAuthenticated, NotFound, Throttled
from app.services.auth import AuthService, LoginThrottle
from app.services.maintenance import Maintenance
from tests.builders import ready_topic, ready_video
from tests.conftest import PASSWORD, make_user


async def test_an_invite_is_used_once(container: AppContainer) -> None:
    _, code = await container.auth.create_invite()
    await container.auth.register(code, "alice", PASSWORD)
    with pytest.raises(NotFound):
        await container.auth.register(code, "bob", PASSWORD)


async def test_an_invite_is_used_once_under_a_race(container: AppContainer) -> None:
    _, code = await container.auth.create_invite()
    results = await asyncio.gather(
        container.auth.register(code, "alice", PASSWORD),
        container.auth.register(code, "bob", PASSWORD),
        return_exceptions=True,
    )
    assert sum(isinstance(r, Exception) for r in results) == 1


async def test_an_expired_invite_is_refused(container: AppContainer) -> None:
    later = utcnow() + timedelta(days=8)
    _, code = await container.auth.create_invite(days=7)
    expired = AuthService(container.uow, now=lambda: later)
    with pytest.raises(NotFound):
        await expired.check_invite(code)


async def test_usernames_are_unique_regardless_of_case(container: AppContainer) -> None:
    await make_user(container, "Alice")
    _, code = await container.auth.create_invite()
    with pytest.raises(Exception) as excinfo:
        await container.auth.register(code, "alice", PASSWORD)
    assert getattr(excinfo.value, "status_code", None) in (409, 422)


async def test_login_throttling(container: AppContainer) -> None:
    await make_user(container, "alice")
    auth = AuthService(container.uow, throttle=LoginThrottle())
    for _ in range(5):
        with pytest.raises(NotAuthenticated):
            await auth.login("alice", "wrong", "10.0.0.1")
    with pytest.raises(Throttled):
        await auth.login("alice", PASSWORD, "10.0.0.1")  # refused even with the right password


async def test_password_reset_ends_the_sessions(container: AppContainer) -> None:
    await make_user(container, "alice")
    session = await container.auth.login("alice", PASSWORD, None)
    await container.auth.reset_password("alice", "a brand new password")
    with pytest.raises(NotAuthenticated):
        await container.auth.user_for_token(session.token)
    await container.auth.login("alice", "a brand new password", None)


async def test_account_deletion_removes_everything(container: AppContainer) -> None:
    user = await make_user(container, "alice")
    topic_id = await ready_topic(container, user.id)
    video_id = await ready_video(container, topic_id)
    assert container.media.video_dir(video_id).exists()
    await container.account.delete_account(user.id, PASSWORD)
    async with container.uow.read() as r:
        assert await r.session.scalar(select(func.count()).select_from(User)) == 0
        assert await r.session.scalar(select(func.count()).select_from(Topic)) == 0
        assert await r.session.scalar(select(func.count()).select_from(AuthSession)) == 0
    assert not container.media.video_dir(video_id).exists()


async def test_account_deletion_needs_the_password(container: AppContainer) -> None:
    user = await make_user(container, "alice")
    with pytest.raises(Exception) as excinfo:
        await container.account.delete_account(user.id, "wrong")
    assert getattr(excinfo.value, "status_code", None) == 422


async def test_cleanup_and_backup(container: AppContainer) -> None:
    await make_user(container, "alice")
    _, _code = await container.auth.create_invite(days=1)
    later = utcnow() + timedelta(days=45)
    maintenance = Maintenance(
        container.db,
        container.uow,
        container.settings.data_dir / "backups",
        now=lambda: later,
    )
    await maintenance.run_once()
    async with container.uow.read() as r:
        assert await r.session.scalar(select(func.count()).select_from(AuthSession)) == 0
        # The used invite (alice's) and the expired one are both older than 30 days.
        assert await r.session.scalar(select(func.count()).select_from(Invite)) == 0
    backups = list((container.settings.data_dir / "backups").glob("app-*.db"))
    assert len(backups) == 1 and backups[0].stat().st_size > 0

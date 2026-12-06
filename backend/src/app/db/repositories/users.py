"""Users and sessions (docs/backend.md §3.0)."""

from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuthSession, User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def get(self, user_id: int) -> User | None:
        return await self.s.get(User, user_id)

    async def by_username_key(self, key: str) -> User | None:
        return await self.s.scalar(select(User).where(User.username_key == key))

    def add(self, user: User) -> None:
        self.s.add(user)

    async def delete(self, user: User) -> None:
        await self.s.delete(user)


class SessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def by_token_hash(self, token_hash: str) -> AuthSession | None:
        return await self.s.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash))

    def add(self, row: AuthSession) -> None:
        self.s.add(row)

    async def delete_by_token_hash(self, token_hash: str) -> None:
        await self.s.execute(delete(AuthSession).where(AuthSession.token_hash == token_hash))

    async def delete_for_user(self, user_id: int) -> None:
        await self.s.execute(delete(AuthSession).where(AuthSession.user_id == user_id))

    async def delete_expired(self, now: datetime) -> None:
        await self.s.execute(delete(AuthSession).where(AuthSession.expires_at < now))

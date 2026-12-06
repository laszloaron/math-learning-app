"""API keys and settings (docs/backend.md §3.0): one row each per learner."""

from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import UserApiKey, UserSettings


class KeyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def get(self, user_id: int) -> UserApiKey | None:
        return await self.s.get(UserApiKey, user_id)

    def add(self, row: UserApiKey) -> None:
        self.s.add(row)

    async def delete(self, user_id: int) -> None:
        await self.s.execute(delete(UserApiKey).where(UserApiKey.user_id == user_id))

    async def all(self) -> Sequence[UserApiKey]:
        return (await self.s.scalars(select(UserApiKey))).all()

    async def settings(self, user_id: int) -> UserSettings:
        row = await self.s.get(UserSettings, user_id)
        if row is None:  # created with the user; this only guards old or broken rows
            row = UserSettings(user_id=user_id, last_models={})
            self.s.add(row)
        return row

"""Invites (docs/backend.md §3.0, US-40)."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Invite


class InviteRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def by_code_hash(self, code_hash: str) -> Invite | None:
        return await self.s.scalar(select(Invite).where(Invite.code_hash == code_hash))

    async def get(self, invite_id: int) -> Invite | None:
        return await self.s.get(Invite, invite_id)

    def add(self, invite: Invite) -> None:
        self.s.add(invite)

    async def delete(self, invite: Invite) -> None:
        await self.s.delete(invite)

    async def list_open(self, now: datetime) -> Sequence[Invite]:
        query = (
            select(Invite)
            .where(Invite.used_at.is_(None), Invite.expires_at >= now)
            .order_by(Invite.expires_at)
        )
        return (await self.s.scalars(query)).all()

    async def delete_old(self, cutoff: datetime) -> None:
        """Used or expired invites older than the cutoff (the daily cleanup)."""
        await self.s.execute(
            delete(Invite).where(
                or_(Invite.used_at < cutoff, Invite.expires_at < cutoff),
            )
        )

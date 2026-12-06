"""The LLM call log (docs/backend.md §3.8), written by `StepLLM` in its own short transaction."""

from app.db.database import Database
from app.db.models import LlmCall


class LlmCallRepository:
    """Writes one row per provider call. It owns its transaction (B6: never inside a job's)."""

    def __init__(self, db: Database) -> None:
        self.db = db

    async def add(self, row: LlmCall) -> None:
        async with self.db.write_session() as session, session.begin():
            session.add(row)

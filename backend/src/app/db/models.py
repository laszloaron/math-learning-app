"""ORM tables (docs/backend.md §3). Filled in implementation-plan step 4.1."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base of the tables. Views use a separate `ViewBase` (backend.md §4)."""

"""The error a failed lesson check raises (docs/sandbox.md §6.2, §7.3).

Its own module so that layout.py and checks.py can both raise it without importing each other.
"""

from typing import Any, Literal

CheckKind = Literal["state", "timing", "layout"]


class LessonCheckError(Exception):
    """A storyboard check failed. `step` is None when raised outside a step (e.g. by place());
    LessonScene fills in the current step before writing the report."""

    def __init__(
        self,
        kind: CheckKind,
        message: str,
        *,
        step: int | None = None,
        ids: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.kind: CheckKind = kind
        self.message = message
        self.step = step
        self.ids = ids or []

    def to_report(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "step": self.step,
            "ids": self.ids,
            "message": self.message,
            "line": None,
            "traceback": None,
        }

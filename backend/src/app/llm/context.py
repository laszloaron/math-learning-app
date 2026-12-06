"""The job ID reaches the call log through a ContextVar set by `JobContext` (docs/backend.md
§6.2): passing it through every pipeline signature only for logging would clutter them all."""

from contextvars import ContextVar

current_job_id: ContextVar[int | None] = ContextVar("current_job_id", default=None)

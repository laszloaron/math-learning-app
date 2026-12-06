"""Logging (backend.md §10; B13 and architecture.md §5 "Data rules": keys, secrets and learner
content are never logged).

- `install_log_filters()`: the invite check is `GET /api/auth/invites/{code}` (architecture.md
  §6), so the code is part of the URL path, and uvicorn's access log writes every path. A filter
  replaces the code with `***` before the record is formatted.
- `configure_app_logging()`: the `app.*` loggers print at INFO to stderr (uvicorn configures only
  its own loggers, so without this only warnings reached the console, through Python's
  last-resort handler). The app's log lines carry metadata only (ids, kinds, steps, models,
  times, token counts). An exception's *message* can quote learner content (a Pydantic error
  shows the LLM output it rejected), so outside development a traceback keeps its frames
  (file, line, function) and the exception types, but not the messages.
"""

import logging
import re
import sys
import traceback
from types import TracebackType

type ExcInfo = (
    tuple[type[BaseException], BaseException, TracebackType | None] | tuple[None, None, None]
)

INVITE_PATH = re.compile(r"(/api/auth/invites/)[^/?#\s\"]+")
HIDDEN = "(message hidden: it may contain learner content)"


def redact(text: str) -> str:
    return INVITE_PATH.sub(r"\1***", text)


class RedactSecrets(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(redact(a) if isinstance(a, str) else a for a in record.args)
        return True


def install_log_filters() -> None:
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, RedactSecrets) for f in access.filters):
        access.addFilter(RedactSecrets())


def safe_traceback(exc: BaseException) -> str:
    """The traceback with every exception message in the chain replaced by `HIDDEN`."""
    chain: list[BaseException] = []
    current: BaseException | None = exc
    while current is not None and all(current is not seen for seen in chain):
        chain.append(current)
        current = current.__cause__ or (
            None if current.__suppress_context__ else current.__context__
        )
    parts: list[str] = []
    for i, item in enumerate(reversed(chain)):
        if i:
            parts.append("\nThe above exception led to the following one:\n\n")
        parts.append("Traceback (most recent call last):\n")
        parts.extend(traceback.format_tb(item.__traceback__))
        parts.append(f"{type(item).__module__}.{type(item).__qualname__} {HIDDEN}\n")
    return "".join(parts).rstrip("\n")


class AppFormatter(logging.Formatter):
    def __init__(self, *, show_exception_messages: bool) -> None:
        super().__init__("%(levelname)s:     %(name)s: %(message)s")
        self.show_exception_messages = show_exception_messages

    def formatException(self, ei: ExcInfo) -> str:
        if self.show_exception_messages or ei[1] is None:
            return super().formatException(ei)
        return safe_traceback(ei[1])


class _AppHandler(logging.StreamHandler):  # pyright: ignore[reportMissingTypeArgument]
    """Marker class, so a second `create_app()` (tests) doesn't add a second handler."""


def configure_app_logging(*, show_exception_messages: bool) -> None:
    logger = logging.getLogger("app")
    logger.setLevel(logging.INFO)
    for handler in logger.handlers:
        if isinstance(handler, _AppHandler):
            logger.removeHandler(handler)
    handler = _AppHandler(sys.stderr)
    handler.setFormatter(AppFormatter(show_exception_messages=show_exception_messages))
    handler.addFilter(RedactSecrets())
    logger.addHandler(handler)

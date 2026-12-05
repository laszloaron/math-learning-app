"""The shim's FastAPI app and `uv run shim` (docs/llm-shim.md §3, §7).

Chassis only: settings are validated and uvicorn starts. The endpoints, the protection
middleware and the CLI startup checks are built in implementation-plan step 2.
"""

import sys

import uvicorn
from fastapi import FastAPI
from pydantic import ValidationError

from shim.settings import ShimSettings

app = FastAPI(title="llm-shim (dev only)", version="0.1.0")


def load_settings() -> ShimSettings:
    try:
        return ShimSettings()  # pyright: ignore[reportCallIssue]  # values come from env
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(map(str, e['loc'])) or 'settings'}: {e['msg']}" for e in exc.errors()
        )
        raise SystemExit(f"llm-shim refuses to start: {problems}") from None


def run() -> None:
    settings = load_settings()
    # TODO(implementation-plan 2.4): startup checks of llm-shim.md §7 (native executable,
    # `claude --version`, host warning).
    print(f"llm-shim listening on http://{settings.host}:{settings.port}", file=sys.stderr)
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="info")

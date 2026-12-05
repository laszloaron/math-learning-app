"""Shared fixtures: settings without the real .env, a runner on the fake CLI, clients."""

import json
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import psutil
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from shim.cli import CliRunner
from shim.main import create_app
from shim.settings import ShimSettings

KEY = "test-key-" + "k" * 32
HOST = "127.0.0.1:8001"
BASE_URL = f"http://{HOST}"
FAKE_CLAUDE = Path(__file__).with_name("fake_claude.py")
CLI_VERSION = "2.1.337"


def make_settings(**overrides: Any) -> ShimSettings:
    values: dict[str, Any] = {"api_key": KEY, **overrides}
    return ShimSettings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]


def make_runner(timeout_s: float = 30, allow_api_key: bool = False) -> CliRunner:
    return CliRunner(
        [sys.executable, str(FAKE_CLAUDE)], timeout_s=timeout_s, allow_api_key=allow_api_key
    )


def make_app(
    settings: ShimSettings | None = None, runner: CliRunner | None = None, **kwargs: Any
) -> FastAPI:
    return create_app(settings or make_settings(), runner or make_runner(), CLI_VERSION, **kwargs)


def auth_headers(key: str = KEY) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


def chat_body(text: str = "What is 2 + 2?", **extra: Any) -> dict[str, Any]:
    return {
        "model": "haiku",
        "messages": [
            {"role": "system", "content": "You are a math tutor."},
            {"role": "user", "content": text},
        ],
        **extra,
    }


def wait_gone(pid: int, timeout_s: float = 10) -> bool:
    """True once the process no longer runs (gone or a zombie waiting to be reaped)."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            if psutil.Process(pid).status() == psutil.STATUS_ZOMBIE:
                return True
        except psutil.NoSuchProcess:
            return True
        time.sleep(0.1)
    return False


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("SHIM_API_KEY", "SHIM_MODELS", "SHIM_HOST", "SHIM_PORT", "FAKE_CLAUDE_SCRIPT"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    """script(stdout=..., exit=..., sleep=..., spawn_child=...) scripts the fake CLI."""

    def set_script(**behaviour: Any) -> None:
        monkeypatch.setenv("FAKE_CLAUDE_SCRIPT", json.dumps(behaviour))

    return set_script


@pytest.fixture
def record(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Callable[[], dict[str, Any]]:
    """record() returns what the fake CLI received in the last call."""
    path = tmp_path / "fake_claude_record.json"
    monkeypatch.setenv("FAKE_CLAUDE_RECORD", str(path))
    return lambda: json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def record_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    path = tmp_path / "fake_claude_record.json"
    monkeypatch.setenv("FAKE_CLAUDE_RECORD", str(path))
    return path


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(make_app(), base_url=BASE_URL, headers=auth_headers()) as test_client:
        yield test_client

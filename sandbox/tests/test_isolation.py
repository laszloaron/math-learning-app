"""Isolation in the real container (docs/sandbox.md §8, §9 "Isolation"). These run generated-style
code through the same runners the endpoints use. Only meaningful with the compose settings:
`docker compose -f compose.yaml -f compose.test.yaml run --rm sandbox-test` (marker `container`).
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from sandbox import procs

pytestmark = [pytest.mark.container, pytest.mark.linux]

LIMITS = procs.Limits(wall_s=10, cpu_s=8, address_space_mb=512, nproc=64, file_size_mb=10)


async def run(code: str, tmp_path: Path) -> procs.ProcResult:
    return await procs.run_child(
        [sys.executable, "-I", "-c", code],
        cwd=tmp_path,
        env=procs.base_env(tmp_path),
        limits=LIMITS,
    )


async def test_no_internet(tmp_path: Path) -> None:
    code = (
        "import socket\n"
        "try:\n"
        "    socket.create_connection(('1.1.1.1', 53), timeout=3)\n"
        "    print('CONNECTED')\n"
        "except OSError as e:\n"
        "    print('blocked', e)\n"
    )
    result = await run(code, tmp_path)
    assert "blocked" in result.stdout, result.stdout


async def test_no_dns(tmp_path: Path) -> None:
    code = (
        "import socket\n"
        "try:\n"
        "    socket.getaddrinfo('example.com', 443)\n"
        "    print('RESOLVED')\n"
        "except OSError:\n"
        "    print('blocked')\n"
    )
    assert "blocked" in (await run(code, tmp_path)).stdout


@pytest.mark.parametrize(
    "target", ["/opt/lessonlib/lesson/evil.py", "/app/src/x", "/etc/x", "/home/x"]
)
async def test_only_tmp_is_writable(tmp_path: Path, target: str) -> None:
    code = (
        "try:\n"
        f"    open({target!r}, 'w').write('x')\n"
        "    print('WROTE')\n"
        "except OSError:\n"
        "    print('read-only')\n"
    )
    assert "read-only" in (await run(code, tmp_path)).stdout


def test_no_secrets_in_the_environment() -> None:
    environ = Path("/proc/self/environ").read_bytes().decode(errors="replace").split("\0")
    names = {entry.split("=", 1)[0] for entry in environ if entry}
    suspicious = {
        n for n in names if any(w in n.upper() for w in ("KEY", "SECRET", "TOKEN", "PASSWORD"))
    }
    assert not suspicious, suspicious
    assert "APP_ENCRYPTION_KEY" not in os.environ


def test_runs_as_non_root() -> None:
    assert os.getuid() != 0


def test_lesson_importable_in_isolated_mode() -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-c", "import lesson; print(lesson.__version__)"],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr


def test_inter_font_installed() -> None:
    import manimpango

    assert "Inter" in manimpango.list_fonts()

"""The child-process runner (docs/sandbox.md X2, §9 `procs` row). Linux only."""

import asyncio
import os
import sys
import time
from pathlib import Path

import pytest

from sandbox import procs

pytestmark = pytest.mark.linux

LIMITS = procs.Limits(wall_s=5, cpu_s=4, address_space_mb=512, nproc=64, file_size_mb=10)


async def run(
    code: str, tmp_path: Path, limits: procs.Limits = LIMITS, **kw: object
) -> procs.ProcResult:
    return await procs.run_child(
        [sys.executable, "-I", "-c", code],
        cwd=tmp_path,
        env=procs.base_env(tmp_path),
        limits=limits,
        **kw,  # type: ignore[arg-type]
    )


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


async def test_exit_code_and_output(tmp_path: Path) -> None:
    result = await run(
        "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)", tmp_path
    )
    assert result.exit_code == 3
    assert result.stdout.strip() == "out"
    assert result.stderr.strip() == "err"
    assert not result.timed_out


async def test_timeout_kills_the_whole_group(tmp_path: Path) -> None:
    pid_file = tmp_path / "grandchild.pid"
    code = (
        "import subprocess, sys, time\n"
        "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"open({str(pid_file)!r}, 'w').write(str(p.pid))\n"
        "time.sleep(60)\n"
    )
    limits = procs.Limits(wall_s=1.5, cpu_s=4, address_space_mb=512, nproc=64, file_size_mb=10)
    started = time.monotonic()
    result = await run(code, tmp_path, limits)
    assert result.timed_out
    assert time.monotonic() - started < 5
    grandchild = int(pid_file.read_text())
    await asyncio.sleep(0.2)
    assert not alive(grandchild)


async def test_cpu_limit(tmp_path: Path) -> None:
    limits = procs.Limits(wall_s=10, cpu_s=1, address_space_mb=512, nproc=64, file_size_mb=10)
    result = await run("while True: pass", tmp_path, limits)
    assert result.cpu_limit_hit or result.killed


async def test_fork_bomb_stops_at_the_process_limit(tmp_path: Path) -> None:
    code = (
        "import os\n"
        "n = 0\n"
        "try:\n"
        "    while True:\n"
        "        if os.fork() == 0:\n"
        "            import time; time.sleep(30)\n"
        "        n += 1\n"
        "except OSError:\n"
        "    print('limit', n)\n"
    )
    limits = procs.Limits(wall_s=5, cpu_s=4, address_space_mb=512, nproc=16, file_size_mb=10)
    result = await run(code, tmp_path, limits)
    # Either the parent saw the limit, or the run was killed at the wall clock; never a hang.
    assert "limit" in result.stdout or result.timed_out


async def test_memory_bomb(tmp_path: Path) -> None:
    result = await run("x = bytearray(2 * 1024**3)", tmp_path)
    assert "MemoryError" in result.stderr


async def test_output_is_capped(tmp_path: Path) -> None:
    result = await run("print('x' * 10_000_000)", tmp_path)
    assert result.output_truncated
    assert len(result.stdout) <= LIMITS.output_bytes
    assert result.exit_code == 0


async def test_file_size_limit(tmp_path: Path) -> None:
    code = "open('big', 'wb').write(b'0' * 20 * 1024 * 1024)"
    result = await run(code, tmp_path)
    assert result.exit_code != 0
    assert (tmp_path / "big").stat().st_size <= 10 * 1024 * 1024


async def test_disconnect_kills_the_child(tmp_path: Path) -> None:
    calls = 0

    async def gone() -> bool:
        nonlocal calls
        calls += 1
        return calls >= 2

    started = time.monotonic()
    with pytest.raises(procs.Disconnected):
        await run("import time; time.sleep(60)", tmp_path, is_disconnected=gone)
    assert time.monotonic() - started < 3


async def test_result_pipe(tmp_path: Path) -> None:
    code = (
        "import os\n"
        "fd = int(os.environ['SANDBOX_RESULT_FD'])\n"
        "os.write(fd, b'secret result')\n"
        "print('printed result')\n"
    )
    result = await run(code, tmp_path, result_pipe=True)
    assert result.result == b"secret result"
    assert result.stdout.strip() == "printed result"


async def test_environment_is_only_the_base(tmp_path: Path) -> None:
    os.environ["SANDBOX_TEST_SECRET"] = "do-not-pass"
    try:
        result = await run("import os; print(sorted(os.environ))", tmp_path)
    finally:
        del os.environ["SANDBOX_TEST_SECRET"]
    assert "SANDBOX_TEST_SECRET" not in result.stdout

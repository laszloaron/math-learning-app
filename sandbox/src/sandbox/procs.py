"""Child processes for generated code (docs/sandbox.md X1, X2).

Every run: its own process group (session), rlimits set before exec, a wall-clock timeout, capped
stdout/stderr (the rest is drained and dropped), and an optional private result pipe. On timeout,
cancellation or client disconnect the whole group is killed (SIGKILL), so grandchildren (LaTeX,
the encoder) die too. The container is the security boundary; these limits keep one runaway run
from taking the service down.

Linux only (the sandbox image). Imported on other systems for type checking and the static tests.
"""

import asyncio
import contextlib
import os
import signal
import sys
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

DISCONNECT_POLL_S = 0.5
CHUNK = 65536

DisconnectCheck = Callable[[], Awaitable[bool]]  # e.g. Request.is_disconnected


@dataclass(frozen=True)
class Limits:
    wall_s: float
    cpu_s: int
    address_space_mb: int
    nproc: int
    file_size_mb: int
    output_bytes: int = 64 * 1024


@dataclass
class ProcResult:
    exit_code: int | None  # None if killed by us before it exited by itself
    term_signal: int | None  # the signal that ended it, if any
    stdout: str
    stderr: str
    timed_out: bool
    output_truncated: bool
    result: bytes | None  # what the child wrote to its private result pipe
    duration_ms: int
    extra: dict[str, object] = field(default_factory=dict)

    @property
    def cpu_limit_hit(self) -> bool:
        return self.term_signal == getattr(signal, "SIGXCPU", -1)

    @property
    def killed(self) -> bool:
        return self.term_signal == signal.SIGKILL


class Disconnected(Exception):
    """The client went away; the child was killed."""


def _set_limits(limits: Limits) -> Callable[[], None]:
    def apply() -> None:  # runs in the child between fork and exec
        import resource

        mb = 1024 * 1024
        resource.setrlimit(resource.RLIMIT_CPU, (limits.cpu_s, limits.cpu_s + 2))
        resource.setrlimit(
            resource.RLIMIT_AS, (limits.address_space_mb * mb, limits.address_space_mb * mb)
        )
        resource.setrlimit(resource.RLIMIT_NPROC, (limits.nproc, limits.nproc))
        resource.setrlimit(
            resource.RLIMIT_FSIZE, (limits.file_size_mb * mb, limits.file_size_mb * mb)
        )
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    return apply


def kill_group(proc: asyncio.subprocess.Process) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(proc.pid, signal.SIGKILL)  # the child is its session's group leader
    with contextlib.suppress(ProcessLookupError):
        proc.kill()


async def _drain(stream: asyncio.StreamReader | None, cap: int) -> tuple[bytes, bool]:
    """Read everything (so the child never blocks on a full pipe), keep the last `cap` bytes:
    the error that ended a run is at the end of its output."""
    if stream is None:
        return b"", False
    kept = bytearray()
    truncated = False
    while chunk := await stream.read(CHUNK):
        kept += chunk
        if len(kept) > cap:
            del kept[: len(kept) - cap]
            truncated = True
    return bytes(kept), truncated


def _read_result_pipe(fd: int, cap: int) -> bytes:
    data = bytearray()
    with os.fdopen(fd, "rb", buffering=0) as pipe:
        while len(data) <= cap and (chunk := pipe.read(CHUNK)):
            data += chunk
    return bytes(data[:cap])


async def run_child(
    argv: Sequence[str],
    *,
    cwd: Path,
    env: Mapping[str, str],
    limits: Limits,
    stdin: bytes = b"",
    result_pipe: bool = False,
    is_disconnected: Callable[[], Awaitable[bool]] | None = None,
) -> ProcResult:
    """Run one child to completion, timeout or disconnect.

    With `result_pipe`, the child gets the write end of a private pipe; its number is in the
    environment variable SANDBOX_RESULT_FD. The child side hides it from the generated code.
    """
    if sys.platform == "win32":  # pragma: no cover - the sandbox runs on Linux
        raise RuntimeError("the sandbox process runner needs Linux")

    child_env = dict(env)
    read_fd = write_fd = -1
    pass_fds: tuple[int, ...] = ()
    if result_pipe:
        read_fd, write_fd = os.pipe()
        child_env["SANDBOX_RESULT_FD"] = str(write_fd)
        pass_fds = (write_fd,)

    started = time.monotonic()
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            cwd=cwd,
            env=child_env,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            start_new_session=True,  # own session = own process group (X2)
            preexec_fn=_set_limits(limits),
            pass_fds=pass_fds,
        )
    finally:
        if write_fd >= 0:
            os.close(write_fd)  # only the child keeps the write end

    result_task = (
        asyncio.ensure_future(asyncio.to_thread(_read_result_pipe, read_fd, limits.output_bytes))
        if result_pipe
        else None
    )
    out_task = asyncio.ensure_future(_drain(proc.stdout, limits.output_bytes))
    err_task = asyncio.ensure_future(_drain(proc.stderr, limits.output_bytes))

    async def feed() -> None:
        if proc.stdin is None:
            return
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            proc.stdin.write(stdin)
            await proc.stdin.drain()
        proc.stdin.close()

    timed_out = False
    try:
        await feed()
        deadline = started + limits.wall_s
        wait_task = asyncio.ensure_future(proc.wait())
        while not wait_task.done():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                timed_out = True
                kill_group(proc)
                break
            await asyncio.wait({wait_task}, timeout=min(DISCONNECT_POLL_S, remaining))
            if not wait_task.done() and is_disconnected is not None and await is_disconnected():
                kill_group(proc)
                await proc.wait()
                raise Disconnected
        await proc.wait()
    except BaseException:
        kill_group(proc)
        with contextlib.suppress(Exception):
            await asyncio.shield(proc.wait())
        for task in (out_task, err_task, result_task):
            if task is not None:
                task.cancel()
        raise
    finally:
        # Children of the child (same group) may still hold the pipes open.
        kill_group(proc)

    stdout, out_cut = await out_task
    stderr, err_cut = await err_task
    result = await result_task if result_task is not None else None

    code = proc.returncode
    term_signal = -code if code is not None and code < 0 else None
    return ProcResult(
        exit_code=None if timed_out else code,
        term_signal=term_signal,
        stdout=stdout.decode("utf-8", errors="replace"),
        stderr=stderr.decode("utf-8", errors="replace"),
        timed_out=timed_out,
        output_truncated=out_cut or err_cut,
        result=result or None,
        duration_ms=int((time.monotonic() - started) * 1000),
    )


def base_env(home: Path) -> dict[str, str]:
    """The child's whole environment: nothing inherited from the service (no secrets exist,
    but nothing is passed by accident either). TeX file access stays restricted (§5)."""
    return {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": str(home),
        "TMPDIR": str(home),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUNBUFFERED": "1",
        # One BLAS thread: predictable CPU use, and thread stacks don't eat the address space.
        "OPENBLAS_NUM_THREADS": "1",
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "TEXMFVAR": str(home / "texmf-var"),
        "TEXMFCONFIG": str(home / "texmf-config"),
        "shell_escape": "f",
        "openin_any": "p",
        "openout_any": "p",
    }

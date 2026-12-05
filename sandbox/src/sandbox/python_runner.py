"""/python/run: `solution_code` -> one finite float or a typed error (docs/sandbox.md §3, §4;
test-pipeline.md §8.2: the code assigns ANSWER)."""

import json
import shutil
import sys
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path

from sandbox import procs
from sandbox.schemas import PythonError, PythonRunRequest, PythonRunResponse
from sandbox.static_checks import check_python

RUNNER = Path(__file__).with_name("runner_python.py")


def limits(timeout_s: float) -> procs.Limits:
    """§4 step 5: 10 s wall, 8 s CPU, 512 MB address space, 64 processes, 10 MB files."""
    return procs.Limits(
        wall_s=timeout_s,
        cpu_s=max(1, min(8, int(timeout_s))),
        address_space_mb=512,
        nproc=64,
        file_size_mb=10,
    )


def _from_process(result: procs.ProcResult, timeout_s: float) -> PythonRunResponse:
    if result.timed_out or result.cpu_limit_hit:
        return PythonRunResponse(
            ok=False,
            error=PythonError(kind="timeout", message=f"the code ran longer than {timeout_s:g} s"),
        )
    if result.result is not None:
        try:
            data = json.loads(result.result)
        except ValueError:
            data = None
        if isinstance(data, dict):
            response = PythonRunResponse.model_validate(data)
            response.duration_ms = result.duration_ms
            return response
    if "MemoryError" in result.stderr or result.killed:
        return PythonRunResponse(
            ok=False, error=PythonError(kind="memory", message="the code ran out of memory")
        )
    tail = result.stderr.strip().splitlines()[-1:] or [f"exit code {result.exit_code}"]
    return PythonRunResponse(
        ok=False, error=PythonError(kind="runtime", message=f"the run crashed: {tail[0][:500]}")
    )


async def run_python(
    request: PythonRunRequest, is_disconnected: Callable[[], Awaitable[bool]] | None = None
) -> PythonRunResponse:
    problem = check_python(request.code)
    if problem is not None:
        return PythonRunResponse(
            ok=False,
            error=PythonError(kind=problem.kind, message=problem.message, line=problem.line),  # pyright: ignore[reportArgumentType]
        )
    workdir = Path(tempfile.mkdtemp(prefix="py-", dir=tempfile.gettempdir()))
    try:
        result = await procs.run_child(
            [sys.executable, "-I", str(RUNNER)],
            cwd=workdir,
            env=procs.base_env(workdir),
            limits=limits(request.timeout_s),
            stdin=request.code.encode("utf-8"),
            result_pipe=True,
            is_disconnected=is_disconnected,
        )
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    return _from_process(result, request.timeout_s)

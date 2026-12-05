"""/manim/render-latex: does each formula compile with MathTex? (docs/sandbox.md §5)."""

import json
import shutil
import sys
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path

from sandbox import procs
from sandbox.schemas import LatexRequest, LatexResponse, LatexResult

RUNNER = Path(__file__).with_name("runner_latex.py")
TIMEOUT_S = 30

LIMITS = procs.Limits(
    wall_s=TIMEOUT_S,
    cpu_s=TIMEOUT_S + 5,
    address_space_mb=2048,
    nproc=128,  # LaTeX and dvisvgm are child processes
    file_size_mb=50,
)


def _parse(result: bytes | None, count: int, timed_out: bool, stderr: str) -> list[LatexResult]:
    done: list[LatexResult] = []
    for line in (result or b"").decode("utf-8", errors="replace").splitlines():
        try:
            done.append(LatexResult.model_validate(json.loads(line)))
        except ValueError:
            break
    if len(done) < count:
        if timed_out:
            first = "the formula check did not finish in time (the formula may loop)"
            rest = "not checked: an earlier formula did not finish in time"
        else:
            tail = (stderr.strip().splitlines() or ["the checker stopped"])[-1][:300]
            first = f"the formula check crashed: {tail}"
            rest = "not checked: the check crashed on an earlier formula"
        done.append(LatexResult(ok=False, error=first))
        done += [LatexResult(ok=False, error=rest) for _ in range(count - len(done))]
    return done[:count]


async def check_formulas(
    request: LatexRequest, is_disconnected: Callable[[], Awaitable[bool]] | None = None
) -> LatexResponse:
    workdir = Path(tempfile.mkdtemp(prefix="tex-", dir=tempfile.gettempdir()))
    try:
        result = await procs.run_child(
            [sys.executable, "-I", str(RUNNER)],
            cwd=workdir,
            env=procs.base_env(workdir),
            limits=LIMITS,
            stdin=json.dumps(request.formulas).encode("utf-8"),
            result_pipe=True,
            is_disconnected=is_disconnected,
        )
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    results = _parse(result.result, len(request.formulas), result.timed_out, result.stderr)
    return LatexResponse(results=results)

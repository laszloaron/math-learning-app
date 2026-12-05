"""The child side of /python/run (docs/sandbox.md §4). Runs as `python -I runner_python.py`.

Self-contained on purpose: under `-I` the service's packages are not importable. Reads the
solution code from stdin, runs it in a fresh namespace, and writes the result as JSON to the
private result pipe, never to stdout: the code can print anything, but it can't fake a result
line. The pipe's descriptor is moved to an unannounced number before the code runs.
"""

import json
import math
import os
import random
import sys
import traceback
from typing import Any

FILENAME = "solution.py"


def _hide_result_pipe() -> int:
    fd = int(os.environ.pop("SANDBOX_RESULT_FD"))
    hidden = 200 + random.SystemRandom().randrange(700)
    os.dup2(fd, hidden, inheritable=False)
    os.close(fd)
    return hidden


def _line_of(exc: BaseException) -> int | None:
    line = None
    for frame in traceback.extract_tb(exc.__traceback__):
        if frame.filename == FILENAME:
            line = frame.lineno
    return line


def _error(kind: str, message: str, line: int | None = None) -> dict[str, Any]:
    return {"ok": False, "error": {"kind": kind, "message": message[:2000], "line": line}}


def _coerce(value: Any) -> dict[str, Any]:
    """int, float, NumPy scalar, 0-d / single-element array, SymPy number -> float (§4 step 4)."""
    number: float | None = None
    module = type(value).__module__ or ""
    if isinstance(value, bool):
        number = None
    elif isinstance(value, int | float) or module.startswith("fractions"):
        number = float(value)
    elif module.startswith("numpy"):
        import numpy as np

        array = np.asarray(value)
        if array.size == 1 and np.issubdtype(array.dtype, np.number):
            item = array.reshape(()).item()
            if not isinstance(item, complex):
                number = float(item)
    elif module.startswith("sympy"):
        import sympy

        if isinstance(value, sympy.Basic) and value.is_number:
            try:
                number = float(sympy.N(value))
            except TypeError:  # complex
                number = None
    if number is None:
        return _error("not_scalar", f"ANSWER must be one real number, got {type(value).__name__}")
    if not math.isfinite(number):
        return _error("not_finite", f"ANSWER is not finite ({number})")
    return {"ok": True, "value": number}


def run(code: str) -> dict[str, Any]:
    namespace: dict[str, Any] = {"__name__": "__solution__"}
    try:
        compiled = compile(code, FILENAME, "exec")
        exec(compiled, namespace)
    except SyntaxError as exc:
        return _error("syntax", f"SyntaxError: {exc.msg}", exc.lineno)
    except MemoryError:
        return _error("memory", "the code ran out of memory")
    except ImportError as exc:
        return _error("import", f"{type(exc).__name__}: {exc}", _line_of(exc))
    except BaseException as exc:
        return _error("runtime", f"{type(exc).__name__}: {exc}", _line_of(exc))
    if "ANSWER" not in namespace:
        return _error("no_answer", "the code did not assign a variable named ANSWER")
    try:
        return _coerce(namespace["ANSWER"])
    except MemoryError:
        return _error("memory", "the code ran out of memory")
    except Exception as exc:
        return _error("not_scalar", f"ANSWER could not be read as a number: {exc}")


def main() -> None:
    result_fd = _hide_result_pipe()
    code = sys.stdin.read()
    result = run(code)
    with os.fdopen(result_fd, "w", encoding="utf-8") as pipe:
        json.dump(result, pipe)


if __name__ == "__main__":
    main()

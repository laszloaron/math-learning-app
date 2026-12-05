"""The child side of /manim/render-latex (docs/sandbox.md §5). Runs as `python -I runner_latex.py`
in a fresh run directory, so Manim's tex_dir (media/Tex under the cwd) is private to this run (X6).

Reads a JSON list of formulas from stdin. For each one it builds `MathTex(formula)`, which runs
LaTeX and dvisvgm without rendering a video, and writes one JSON line to the result pipe as soon
as it is done: if the batch times out, the finished results are not lost.
"""

import json
import os
import re
import sys
from pathlib import Path
from typing import Any, TextIO

_LOG_FILE = re.compile(r"the log file: (.+?)\s*$")
_CONTROL_SEQUENCE = re.compile(r"(\\[A-Za-z@]+)\s*$")


def _hide_result_pipe() -> int:
    fd = int(os.environ.pop("SANDBOX_RESULT_FD"))
    hidden = os.dup(fd)
    os.close(fd)
    return hidden


def _line_of(sequence: str, formula: str) -> int | None:
    """1-based line of the formula that uses `sequence` (not as the prefix of a longer name)."""
    pattern = re.compile(re.escape(sequence) + r"(?![A-Za-z@])")
    for number, line in enumerate(formula.splitlines(), start=1):
        if pattern.search(line):
            return number
    return None


def explain_log(log_file: Path, formula: str) -> str:
    """The first `! …` error of the LaTeX log; for an undefined control sequence also its name
    and the formula line that uses it.

    TeX names the undefined sequence at the end of the error's top context line. The log's
    `l.N` can't give the line: `align*` reads its whole body first, so TeX reports every error
    at the align's end."""
    try:
        lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return "LaTeX failed and wrote no log"
    for index, line in enumerate(lines):
        if not line.startswith("!"):
            continue
        message = line[1:].strip().rstrip(".")
        if message.startswith("Undefined control sequence") and index + 1 < len(lines):
            sequence = _CONTROL_SEQUENCE.search(lines[index + 1])
            if sequence:
                message = f"{message} {sequence.group(1)}"
                number = _line_of(sequence.group(1), formula)
                if number is not None:
                    message = f"{message} (line {number})"
        return message
    return "LaTeX failed without an error line in its log"


def check(formula: str) -> dict[str, Any]:
    from manim import MathTex

    try:
        MathTex(formula)
    except ValueError as exc:
        found = _LOG_FILE.search(str(exc))
        if found:
            return {"ok": False, "error": explain_log(Path(found.group(1)), formula)}
        return {"ok": False, "error": f"ValueError: {exc}"[:500]}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:500]}
    return {"ok": True}


def run(formulas: list[str], out: TextIO) -> None:
    from manim import config

    config.media_dir = str(Path.cwd() / "media")
    config.verbosity = "ERROR"
    for formula in formulas:
        out.write(json.dumps(check(formula)) + "\n")
        out.flush()


def main() -> None:
    result_fd = _hide_result_pipe()
    formulas = json.loads(sys.stdin.read())
    with os.fdopen(result_fd, "w", encoding="utf-8") as out:
        run([str(f) for f in formulas], out)


if __name__ == "__main__":
    main()

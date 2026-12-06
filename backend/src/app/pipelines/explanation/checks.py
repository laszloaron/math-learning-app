"""Stage 2, `ExplanationChecker` (docs/explanation-pipeline.md §4): code, no LLM.

| Check | Rule |
| LaTeX | every formula renders with KaTeX without error |
| Sections | all required headings for the detail level, in order (and no others) |
| Length | word count within 0.5x-1.5x of the target range |
| Non-empty | no empty section |

KaTeX runs in the backend process with an embedded JS engine (`quickjs`, backend.md §10), from
the vendored `katex/katex.min.js` (version in `katex/VERSION`; the frontend pins the same
version, so what passes here renders there).

Error lines are written so the model can act on them (§9.3).
"""

import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.domain.enums import DetailLevel

KATEX_DIR = Path(__file__).resolve().parent / "katex"

SECTIONS: dict[DetailLevel, list[str]] = {
    DetailLevel.FROM_THE_BEGINNING: [
        "Intuition",
        "Definition",
        "Worked Example",
        "Key Properties",
        "Where It Shows Up in ML",
        "Summary",
    ],
    DetailLevel.REFRESH: ["Key Idea", "Formulas", "Example", "Common Pitfalls"],
}
TARGET_WORDS: dict[DetailLevel, tuple[int, int]] = {
    DetailLevel.FROM_THE_BEGINNING: (1200, 2500),
    DetailLevel.REFRESH: (300, 700),
}
LENGTH_TOLERANCE = (0.5, 1.5)
MAX_FORMULA_ERRORS = 10  # enough for the model to act on; keeps the retry prompt short

_HEADING = re.compile(r"^##(?!#)\s*(.*?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")


@dataclass(frozen=True)
class Formula:
    tex: str
    display: bool

    def source(self) -> str:
        return f"$${self.tex}$$" if self.display else f"${self.tex}$"


def strip_code(markdown: str) -> str:
    """Fenced code blocks and inline code hold no math (KaTeX doesn't render inside them)."""
    lines: list[str] = []
    in_fence = False
    for line in markdown.split("\n"):
        if _FENCE.match(line):
            in_fence = not in_fence
            lines.append("")
            continue
        lines.append("" if in_fence else re.sub(r"`[^`\n]*`", " ", line))
    return "\n".join(lines)


def find_formulas(markdown: str) -> tuple[list[Formula], list[str]]:
    """`$$...$$` (display, may span lines) and `$...$` (inline, one line). `\\$` is a dollar
    sign. Returns the formulas and the problems found while scanning (an unclosed delimiter)."""
    text = strip_code(markdown)
    formulas: list[Formula] = []
    problems: list[str] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "\\" and i + 1 < n:
            i += 2
            continue
        if c != "$":
            i += 1
            continue
        display = text.startswith("$$", i)
        start = i + (2 if display else 1)
        end = _closing(text, start, display)
        if end is None:
            snippet = text[i : i + 40].replace("\n", " ")
            problems.append(
                f'Formula starting with "{snippet}" is not closed. Close it with '
                f"{'$$' if display else '$'}, or write \\$ for a dollar sign."
            )
            i = start
            continue
        tex = text[start:end].strip()
        if tex:
            formulas.append(Formula(tex, display))
        i = end + (2 if display else 1)
    return formulas, problems


def _closing(text: str, start: int, display: bool) -> int | None:
    j = start
    while j < len(text):
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if display and text.startswith("$$", j):
            return j
        if not display:
            if c == "\n":
                return None
            if c == "$":
                return j
        j += 1
    return None


_CHECK_JS = """
function __check(tex, display) {
  try {
    katex.renderToString(tex, {displayMode: display, throwOnError: true, strict: 'ignore',
                               trust: false});
    return '';
  } catch (e) {
    return String((e && e.message) || e);
  }
}
"""


class KatexRenderer:
    """KaTeX in QuickJS, loaded on first use. `quickjs.Function` keeps the JS runtime on one
    worker thread (a runtime used from several threads crashes) and serialises calls; a
    formula renders in about a millisecond."""

    def __init__(self, katex_js: Path = KATEX_DIR / "katex.min.js") -> None:
        self._path = katex_js
        self._check: Any = None
        self._lock = threading.Lock()

    def _load(self) -> Any:
        import quickjs  # imported lazily: only this check needs the JS engine

        # KaTeX's UMD wrapper assigns `katex` to the global object when there is no module
        # system, which is the case in QuickJS.
        source = self._path.read_text(encoding="utf-8") + "\n" + _CHECK_JS
        check = quickjs.Function("__check", source)
        check.set_memory_limit(256 * 1024 * 1024)
        check.set_time_limit(5)  # seconds per call
        return check

    def error(self, tex: str, display: bool) -> str | None:
        """KaTeX's message, without the combining underlines (U+0332) it puts under the
        failing part (`\\̲n̲r̲o̲m̲`): the message goes into the rewrite prompt, where those
        would make the LaTeX source unreadable; "at position N" already says where."""
        with self._lock:
            if self._check is None:
                self._check = self._load()
        return str(self._check(tex, display)).replace("̲", "") or None


@dataclass
class CheckResult:
    errors: list[str]

    @property
    def ok(self) -> bool:
        return not self.errors


class ExplanationChecker:
    def __init__(self, katex: KatexRenderer | None = None) -> None:
        self.katex = katex or KatexRenderer()

    def check(self, markdown: str, level: DetailLevel) -> CheckResult:
        errors: list[str] = []
        errors += self._latex(markdown)
        errors += self._sections(markdown, level)
        errors += self._length(markdown, level)
        return CheckResult(errors)

    def _latex(self, markdown: str) -> list[str]:
        formulas, errors = find_formulas(markdown)
        seen: set[Formula] = set()
        for formula in formulas:
            if formula in seen:
                continue
            seen.add(formula)
            message = self.katex.error(formula.tex, formula.display)
            if message:
                source = formula.source()
                if len(source) > 120:
                    source = source[:117] + "..."
                errors.append(f'Formula "{source}" does not render in KaTeX: "{message}".')
            if len(errors) >= MAX_FORMULA_ERRORS:
                break
        return errors

    @staticmethod
    def sections(markdown: str) -> list[tuple[str, str]]:
        """(heading, body) for every level-2 heading, outside code blocks."""
        result: list[tuple[str, list[str]]] = []
        for line in strip_code(markdown).split("\n"):
            match = _HEADING.match(line)
            if match:
                result.append((match.group(1).strip(), []))
            elif result:
                result[-1][1].append(line)
        return [(h, "\n".join(body)) for h, body in result]

    def _sections(self, markdown: str, level: DetailLevel) -> list[str]:
        required = SECTIONS[level]
        order = ", ".join(required)
        found = self.sections(markdown)
        headings = [h for h, _ in found]
        errors: list[str] = []
        for name in required:
            if name not in headings:
                errors.append(f'Missing section "## {name}". Required order: {order}.')
        extra = [h for h in headings if h not in required]
        for name in extra:
            errors.append(f'Unexpected section "## {name}". Use only these sections: {order}.')
        present = [h for h in headings if h in required]
        if not errors and present != required:
            errors.append(f"The sections are not in the required order: {order}.")
        if len(set(present)) != len(present):
            errors.append(f"A section appears twice. Use each of these once: {order}.")
        for heading, body in found:
            if heading in required and not body.strip():
                errors.append(f'Section "## {heading}" is empty.')
        return errors

    @staticmethod
    def word_count(markdown: str) -> int:
        return len(markdown.split())

    def _length(self, markdown: str, level: DetailLevel) -> list[str]:
        low, high = TARGET_WORDS[level]
        words = self.word_count(markdown)
        if low * LENGTH_TOLERANCE[0] <= words <= high * LENGTH_TOLERANCE[1]:
            return []
        return [f"Length is {words} words; the target is {low}-{high}."]

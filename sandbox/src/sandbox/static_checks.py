"""AST checks before any process starts (docs/sandbox.md §4 step 1, §6.1 step 2).

These are for fast, clear error messages, not for security (X1): the container is the boundary.
The backend runs the same scene checks before calling (video-pipeline.md step 3).
"""

import ast
from dataclasses import dataclass
from typing import Literal

CheckKind = Literal["syntax", "import", "state"]

PYTHON_MAX_LINES = 200
SCENE_MAX_LINES = 600

PYTHON_ALLOWED_MODULES = frozenset({"math", "fractions", "numpy", "sympy"})
BANNED_NAMES = frozenset({"open", "exec", "eval", "compile", "__import__", "input", "breakpoint"})

SCENE_CLASS = "GeneratedScene"
SCENE_BASE = "LessonScene"


@dataclass(frozen=True)
class CheckError:
    kind: CheckKind
    message: str
    line: int | None = None


def _parse(code: str, max_lines: int, filename: str) -> ast.Module | CheckError:
    lines = code.count("\n") + 1
    if lines > max_lines:
        return CheckError("syntax", f"the code has {lines} lines; at most {max_lines} are allowed")
    try:
        return ast.parse(code, filename=filename)
    except SyntaxError as exc:
        text = f": {exc.text.strip()}" if exc.text else ""
        return CheckError("syntax", f"SyntaxError: {exc.msg}{text}", exc.lineno)


def _banned_name(tree: ast.AST, *, dunder_attributes: bool) -> CheckError | None:
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            return CheckError("import", f"`{node.id}` is not allowed", node.lineno)
        if dunder_attributes and isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            return CheckError("import", f"attribute `{node.attr}` is not allowed", node.lineno)
    return None


# --- /python/run ------------------------------------------------------------------------------


def check_python(code: str) -> CheckError | None:
    """§4: parses, ≤ 200 lines, imports only math/fractions/numpy/sympy, no obvious escapes."""
    tree = _parse(code, PYTHON_MAX_LINES, "solution.py")
    if isinstance(tree, CheckError):
        return tree
    for node in ast.walk(tree):
        modules: list[str] = []
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                return CheckError("import", "relative imports are not allowed", node.lineno)
            modules = [node.module or ""]
        for module in modules:
            if module.split(".")[0] not in PYTHON_ALLOWED_MODULES:
                allowed = ", ".join(sorted(PYTHON_ALLOWED_MODULES))
                return CheckError(
                    "import",
                    f"import of `{module}` is not allowed (only {allowed})",
                    getattr(node, "lineno", None),
                )
    return _banned_name(tree, dunder_attributes=True)


# --- /manim/render-scene ----------------------------------------------------------------------

_ALLOWED_SCENE_IMPORTS = "`from manim import *`, `from lesson import *` and `import numpy as np`"


def _scene_import_ok(node: ast.Import | ast.ImportFrom) -> bool:
    if isinstance(node, ast.ImportFrom):
        return (
            node.level == 0
            and node.module in ("manim", "lesson")
            and len(node.names) == 1
            and node.names[0].name == "*"
        )
    return len(node.names) == 1 and node.names[0].name == "numpy" and node.names[0].asname == "np"


def _step_index(node: ast.With) -> tuple[bool, int | None]:
    """(is a `with self.step(...)` block, its constant index or None)."""
    for item in node.items:
        call = item.context_expr
        if (
            isinstance(call, ast.Call)
            and isinstance(call.func, ast.Attribute)
            and call.func.attr == "step"
            and isinstance(call.func.value, ast.Name)
            and call.func.value.id == "self"
        ):
            if (
                len(call.args) == 1
                and isinstance(call.args[0], ast.Constant)
                and type(call.args[0].value) is int
            ):
                return True, call.args[0].value
            return True, None
    return False, None


def check_scene(code: str, n_steps: int) -> CheckError | None:
    """§6.1 step 2: one `GeneratedScene(LessonScene)` with `construct`; only the three allowed
    imports; `with self.step(k)` for k = 0…n−1 in order."""
    tree = _parse(code, SCENE_MAX_LINES, "scene.py")
    if isinstance(tree, CheckError):
        return tree

    for node in ast.walk(tree):
        if isinstance(node, ast.Import | ast.ImportFrom) and not _scene_import_ok(node):
            return CheckError("import", f"only {_ALLOWED_SCENE_IMPORTS} are allowed", node.lineno)
    if (banned := _banned_name(tree, dunder_attributes=False)) is not None:
        return banned

    classes = [n for n in tree.body if isinstance(n, ast.ClassDef)]
    scene_classes = [c for c in classes if c.name == SCENE_CLASS]
    if len(scene_classes) != 1 or len(classes) != 1:
        names = ", ".join(c.name for c in classes) or "none"
        return CheckError(
            "syntax",
            f"the file must define exactly one class, `class {SCENE_CLASS}({SCENE_BASE}):` "
            f"(found: {names})",
        )
    scene = scene_classes[0]
    bases = [b.id for b in scene.bases if isinstance(b, ast.Name)]
    if bases != [SCENE_BASE] or scene.keywords:
        return CheckError(
            "syntax", f"`{SCENE_CLASS}` must derive from `{SCENE_BASE}` only", scene.lineno
        )
    construct = [n for n in scene.body if isinstance(n, ast.FunctionDef) and n.name == "construct"]
    if not construct:
        return CheckError(
            "syntax", f"`{SCENE_CLASS}` has no `construct(self)` method", scene.lineno
        )

    steps: list[tuple[int | None, int]] = []
    for node in ast.walk(construct[0]):
        if isinstance(node, ast.With):
            is_step, index = _step_index(node)
            if is_step:
                steps.append((index, node.lineno))
    steps.sort(key=lambda s: s[1])  # source order
    for position, (index, line) in enumerate(steps):
        if index is None:
            return CheckError("state", "`self.step(...)` needs a plain integer index", line)
        if index != position:
            return CheckError(
                "state",
                f"steps out of order: found `self.step({index})` where step {position} is expected",
                line,
            )
    if len(steps) != n_steps:
        return CheckError(
            "state",
            f"the storyboard has {n_steps} steps, but construct() has {len(steps)} "
            "`with self.step(k):` blocks",
        )
    return None

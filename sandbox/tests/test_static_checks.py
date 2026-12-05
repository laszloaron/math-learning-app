"""AST checks (docs/sandbox.md §4 step 1, §6.1 step 2)."""

import pytest

from conftest import GOLDEN, golden
from sandbox.static_checks import check_python, check_scene

# --- Python ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "code",
    [
        "ANSWER = 1",
        "import numpy as np\nANSWER = float(np.linalg.det([[2, 1], [1, 3]]))",
        "from fractions import Fraction\nANSWER = Fraction(1, 3)",
        "import sympy\nx = sympy.Symbol('x')\nANSWER = sympy.integrate(x, (x, 0, 1))",
        "import numpy.linalg as la\nANSWER = la.norm([3, 4])",
        "from math import pi\nANSWER = pi",
    ],
)
def test_python_allowed(code: str) -> None:
    assert check_python(code) is None


@pytest.mark.parametrize(
    ("code", "kind", "needle"),
    [
        ("ANSWER = (", "syntax", "SyntaxError"),
        ("import os\nANSWER = 1", "import", "`os`"),
        ("from subprocess import run", "import", "`subprocess`"),
        ("import numpy, socket", "import", "`socket`"),
        ("from . import x", "import", "relative"),
        ("ANSWER = open('/etc/passwd').read()", "import", "`open`"),
        ("ANSWER = eval('1')", "import", "`eval`"),
        ("ANSWER = __import__('os')", "import", "`__import__`"),
        ("ANSWER = ().__class__.__subclasses__()", "import", "attribute `__"),
        ("x = 1\n" * 201, "syntax", "at most 200"),
    ],
)
def test_python_rejected(code: str, kind: str, needle: str) -> None:
    problem = check_python(code)
    assert problem is not None
    assert problem.kind == kind
    assert needle in problem.message


def test_python_syntax_error_has_line() -> None:
    problem = check_python("a = 1\nb = (\n")
    assert problem is not None and problem.line is not None


# --- scenes ------------------------------------------------------------------------------------

HEADER = "from manim import *\nfrom lesson import *\nimport numpy as np\n\n"


def scene(body: str, extra: str = "") -> str:
    return HEADER + extra + "class GeneratedScene(LessonScene):\n    def construct(self):\n" + body


TWO_STEPS = (
    "        with self.step(0):\n            pass\n        with self.step(1):\n            pass\n"
)


@pytest.mark.parametrize("name", GOLDEN)
def test_golden_scenes_pass(name: str) -> None:
    code, storyboard = golden(name)
    assert check_scene(code, len(storyboard["steps"])) is None


def test_helper_functions_are_allowed() -> None:
    assert check_scene(scene(TWO_STEPS, extra="def helper(x):\n    return x\n\n"), 2) is None


@pytest.mark.parametrize(
    ("code", "kind", "needle"),
    [
        (HEADER + "class GeneratedScene(LessonScene):\n    def construct(self)\n", "syntax", ""),
        (scene(TWO_STEPS, extra="import os\n"), "import", "only"),
        (scene(TWO_STEPS, extra="from manim import Circle\n"), "import", "only"),
        (scene(TWO_STEPS, extra="import numpy\n"), "import", "only"),
        (scene(TWO_STEPS, extra="class Other:\n    pass\n"), "syntax", "exactly one class"),
        (
            HEADER + "class GeneratedScene(Scene):\n    def construct(self):\n" + TWO_STEPS,
            "syntax",
            "derive from `LessonScene`",
        ),
        (HEADER + "class GeneratedScene(LessonScene):\n    pass\n", "syntax", "construct"),
        (
            HEADER + "class MyScene(LessonScene):\n    def construct(self):\n        pass\n",
            "syntax",
            "found: MyScene",
        ),
        (scene(TWO_STEPS.replace("step(1)", "step(2)")), "state", "out of order"),
        (scene("        with self.step(0):\n            pass\n"), "state", "has 2 steps"),
        (
            scene("        k = 0\n        with self.step(k):\n            pass\n"),
            "state",
            "integer",
        ),
        (scene(TWO_STEPS + "        open('x')\n"), "import", "`open`"),
        (scene(TWO_STEPS + "        exec('1')\n"), "import", "`exec`"),
    ],
)
def test_scene_rejected(code: str, kind: str, needle: str) -> None:
    problem = check_scene(code, 2)
    assert problem is not None, code
    assert problem.kind == kind
    assert needle in problem.message


def test_scene_line_limit() -> None:
    long = scene(TWO_STEPS + "        x = 1\n" * 600)
    problem = check_scene(long, 2)
    assert problem is not None and "at most 600" in problem.message

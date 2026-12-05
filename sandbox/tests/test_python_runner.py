"""/python/run (docs/sandbox.md §4, §9 `python_runner` row): every error kind, coercion, and a
fake result printed on stdout is ignored. Linux only (the child runs under rlimits)."""

import pytest

from sandbox.python_runner import run_python
from sandbox.schemas import PythonRunRequest

pytestmark = pytest.mark.linux


async def run(code: str, timeout_s: float = 10) -> tuple[bool, float | None, str | None, str]:
    response = await run_python(PythonRunRequest(code=code, timeout_s=timeout_s))
    kind = response.error.kind if response.error else None
    message = response.error.message if response.error else ""
    return response.ok, response.value, kind, message


@pytest.mark.parametrize(
    ("code", "value"),
    [
        ("ANSWER = 5", 5.0),
        ("ANSWER = 2.5", 2.5),
        ("import numpy as np\nANSWER = np.linalg.det(np.array([[2, 1], [1, 3]]))", 5.0),
        ("import numpy as np\nANSWER = np.float32(1.5)", 1.5),
        ("import numpy as np\nANSWER = np.array(3.0)", 3.0),
        ("import numpy as np\nANSWER = np.array([[7]])", 7.0),
        ("import sympy\nANSWER = sympy.Rational(1, 4)", 0.25),
        ("import sympy\nx = sympy.Symbol('x')\nANSWER = sympy.integrate(x**2, (x, 0, 3))", 9.0),
        ("import sympy\nANSWER = sympy.sqrt(2)", 2**0.5),
        ("from fractions import Fraction\nANSWER = Fraction(3, 4)", 0.75),
    ],
)
async def test_coercion(code: str, value: float) -> None:
    ok, got, kind, _ = await run(code)
    assert ok, kind
    assert got == pytest.approx(value)


@pytest.mark.parametrize(
    ("code", "kind"),
    [
        ("ANSWER = (", "syntax"),
        ("import os\nANSWER = 1", "import"),
        ("ANSWER = 1 / 0", "runtime"),
        ("x = 1", "no_answer"),
        ("ANSWER = 'five'", "not_scalar"),
        ("ANSWER = True", "not_scalar"),
        ("import numpy as np\nANSWER = np.array([1, 2])", "not_scalar"),
        ("ANSWER = 1 + 2j", "not_scalar"),
        ("import sympy\nANSWER = sympy.Symbol('x')", "not_scalar"),
        ("ANSWER = float('inf')", "not_finite"),
        ("import math\nANSWER = math.nan", "not_finite"),
        ("while True:\n    pass", "timeout"),
        ("x = [0] * (10**10)", "memory"),
    ],
)
async def test_error_kinds(code: str, kind: str) -> None:
    ok, _, got, _ = await run(code, timeout_s=3)
    assert not ok
    assert got == kind


async def test_runtime_error_names_the_line() -> None:
    response = await run_python(PythonRunRequest(code="a = 1\nb = 0\nANSWER = a / b\n"))
    assert response.error is not None
    assert response.error.line == 3
    assert response.error.message == "ZeroDivisionError: division by zero"


async def test_printed_fake_result_is_ignored() -> None:
    code = 'print(\'{"ok": true, "value": 42.0}\')\nANSWER = 1'
    ok, value, _, _ = await run(code)
    assert ok
    assert value == 1.0


async def test_duration_is_reported() -> None:
    response = await run_python(PythonRunRequest(code="ANSWER = 1"))
    assert response.duration_ms is not None and response.duration_ms > 0

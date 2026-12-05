"""/manim/render-latex (docs/sandbox.md §5). Needs LaTeX (marker `render`)."""

from pathlib import Path

import pytest

from sandbox.latex import check_formulas
from sandbox.runner_latex import explain_log
from sandbox.schemas import LatexRequest


@pytest.mark.render
async def test_good_and_bad_formulas() -> None:
    response = await check_formulas(
        LatexRequest(
            formulas=[r"\mathbf{a}\cdot\mathbf{b}", r"\sumx_i a_i b_i", "x^2^3", r"\frac{1}{2"]
        )
    )
    good, undefined, double, unclosed = response.results
    assert good.ok
    assert undefined.error == r"Undefined control sequence \sumx (line 1)"
    assert double.error == "Double superscript"
    # Manim's MathTex closes unbalanced braces itself, so this renders in a scene too.
    assert unclosed.ok


@pytest.mark.render
async def test_input_outside_the_run_dir_fails() -> None:
    """openin_any=p (§5): a formula can't read files outside its run dir."""
    response = await check_formulas(LatexRequest(formulas=[r"\input{/etc/passwd}"]))
    assert not response.results[0].ok


@pytest.mark.render
async def test_write18_runs_nothing() -> None:
    """shell_escape=f (§5): TeX only logs the command, so the formula may compile; the command
    itself must not run."""
    marker = Path("/tmp/pwned")
    await check_formulas(LatexRequest(formulas=[rf"\immediate\write18{{touch {marker}}}x"]))
    assert not marker.exists()


# The log of MathTex(r"\sumx_i a_i b_i") from Manim 0.22 (align* reports at its end, l.8).
_REAL_LOG = "\n".join(
    [
        "! Undefined control sequence.",
        r"<argument> ...visvgm:raw <g id='unique000'>}\sumx ",
        " " * 50 + r"_i a_i b_i\special {dvisvg...",
        r"l.8 \end{align*}",
        "",
        "The control sequence at the end of the top line",
    ]
)


@pytest.mark.parametrize(
    ("formula", "expected"),
    [
        (r"\sumx_i a_i b_i", r"Undefined control sequence \sumx (line 1)"),
        ("a = b \\\\\n\\sumx_i a_i", r"Undefined control sequence \sumx (line 2)"),
    ],
)
def test_explain_log_names_the_sequence_and_its_line(
    tmp_path: Path, formula: str, expected: str
) -> None:
    log = tmp_path / "x.log"
    log.write_text("This is pdfTeX\n" + _REAL_LOG, encoding="utf-8")
    assert explain_log(log, formula) == expected


def test_explain_log_other_errors_have_no_line(tmp_path: Path) -> None:
    log = tmp_path / "x.log"
    log.write_text("! LaTeX Error: File `/etc/passwd.tex' not found.\n\nl.8 x\n", encoding="utf-8")
    expected = "LaTeX Error: File `/etc/passwd.tex' not found"
    assert explain_log(log, r"\input{/etc/passwd}") == expected

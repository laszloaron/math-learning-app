"""The KaTeX check (explanation-pipeline.md §6, backend.md §10) with the real vendored KaTeX in
QuickJS: valid formulas pass, a broken one is reported with KaTeX's message, readable for the
rewrite prompt."""

from app.pipelines.explanation.checks import ExplanationChecker, KatexRenderer

KATEX = KatexRenderer()


def test_valid_formulas_pass() -> None:
    markdown = (
        r"Inline $D_{\mathrm{KL}}(P\|Q)\ge 0$ and $\nabla f(\mathbf x)$."
        "\n\n$$\n\\begin{aligned} a &= b \\\\ c &= d \\end{aligned}\n$$\n"
    )
    assert ExplanationChecker(KATEX)._latex(markdown) == []  # pyright: ignore[reportPrivateUsage]


def test_a_broken_formula_gets_katex_s_message_without_underlines() -> None:
    message = KATEX.error(r"\nrom{x}", display=False)
    assert message is not None
    assert "Undefined control sequence: \\nrom at position 1" in message
    assert "\u0332" not in message  # KaTeX underlines the failing part; stripped


def test_each_error_names_its_formula() -> None:
    errors = ExplanationChecker(KATEX)._latex(r"Good $x^2$, bad $x^2^3$.")  # pyright: ignore[reportPrivateUsage]
    assert len(errors) == 1
    assert '"$x^2^3$"' in errors[0] and "Double superscript" in errors[0]

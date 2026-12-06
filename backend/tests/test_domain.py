"""Domain level (backend.md §8): `match_key`, the test mix rotation, numeric parsing,
transitions. Plain unit tests."""

import pytest

from app.domain import transitions
from app.domain.enums import ChatStatus, JobStatus, QuestionType, TestStatus, TopicStatus
from app.domain.errors import InvalidState
from app.domain.numeric import abs_tol_for, is_close, parse_number
from app.domain.test_mix import QUESTIONS_PER_TEST, plan_mix
from app.domain.titles import match_key, normalize_stem

MC, NUM, TH = QuestionType.MULTIPLE_CHOICE, QuestionType.NUMERICAL, QuestionType.THEORETICAL


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Singular Value Decomposition (SVD)", "singular value decomposition svd"),
        ("Kullback\u2013Leibler Divergence", "Kullback-Leibler   divergence"),
        ("  Dot Product ", "dot product"),
        ("\uff24\uff2f\uff34 product", "dot product"),  # NFKC: full-width letters
    ],
)
def test_match_key_equal(a: str, b: str) -> None:
    assert match_key(a) == match_key(b)


def test_match_key_differs_for_different_concepts() -> None:
    assert match_key("Gradient") != match_key("Gradient Descent")


def test_normalize_stem_ignores_latex_delimiters() -> None:
    assert normalize_stem("Compute $a \\cdot b$.") == normalize_stem("Compute a \\cdot b")


@pytest.mark.parametrize(
    ("types", "earlier", "expected"),
    [
        ([MC], 0, {MC: 5}),
        ([MC, NUM], 0, {MC: 3, NUM: 2}),
        ([MC, NUM], 1, {MC: 2, NUM: 3}),
        ([TH, MC, NUM], 0, {MC: 2, NUM: 2, TH: 1}),
        ([MC, NUM, TH], 1, {MC: 1, NUM: 2, TH: 2}),
        ([MC, NUM, TH], 2, {MC: 2, NUM: 1, TH: 2}),
        ([MC, NUM, TH], 3, {MC: 2, NUM: 2, TH: 1}),
    ],
)
def test_plan_mix_rotates_the_remainder(
    types: list[QuestionType], earlier: int, expected: dict[QuestionType, int]
) -> None:
    counts = plan_mix(types, earlier)
    assert counts == expected
    assert sum(counts.values()) == QUESTIONS_PER_TEST


def test_plan_mix_needs_a_type() -> None:
    with pytest.raises(ValueError):
        plan_mix([], 0)


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("3", 3.0),
        ("-2.5", -2.5),
        ("2,5", 2.5),
        ("\u22121.5", -1.5),
        ("1e-3", 0.001),
        ("1 000", 1000.0),
        ("3/4", 0.75),
        (".5", 0.5),
    ],
)
def test_parse_number(text: str, value: float) -> None:
    assert parse_number(text) == pytest.approx(value)


@pytest.mark.parametrize("text", [None, "", "abc", "1/0", "nan", "inf", "2x"])
def test_parse_number_rejects(text: str | None) -> None:
    assert parse_number(text) is None


def test_tolerance() -> None:
    assert abs_tol_for(2) == pytest.approx(0.01)
    assert is_close(0.333, 1 / 3, abs_tol_for(2))
    assert not is_close(0.32, 1 / 3, abs_tol_for(2))
    # The relative tolerance wins for large keys.
    assert is_close(1_000_000.5, 1_000_000.0, 0.0)


def test_transitions_allow_the_documented_moves() -> None:
    transitions.check("topic", TopicStatus.GENERATING, TopicStatus.READY)
    transitions.check("test", TestStatus.NOT_STARTED, TestStatus.IN_PROGRESS)
    transitions.check("chat_question", ChatStatus.FAILED, ChatStatus.PENDING)
    transitions.check("job", JobStatus.FAILED, JobStatus.QUEUED)


@pytest.mark.parametrize(
    ("resource", "current", "new"),
    [
        ("test", TestStatus.EVALUATED, TestStatus.IN_PROGRESS),  # no retake (US-30)
        ("chat_question", ChatStatus.ANSWERED, ChatStatus.PENDING),
        ("chat_answer", ChatStatus.VISIBLE, ChatStatus.HELD),
        ("job", JobStatus.SUCCEEDED, JobStatus.QUEUED),
    ],
)
def test_transitions_refuse_the_rest(resource: str, current: str, new: str) -> None:
    assert not transitions.can_move(resource, current, new)
    with pytest.raises(InvalidState):
        transitions.check(resource, current, new)

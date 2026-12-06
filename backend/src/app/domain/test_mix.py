"""Plan the per-type question counts (docs/test-pipeline.md §4 step 1).

5 questions split evenly across the selected types; the remainder rotates between the types
across the earlier tests of the same topic, so no type is always favoured.
"""

from app.domain.enums import QuestionType

QUESTIONS_PER_TEST = 5
TYPE_ORDER = (QuestionType.MULTIPLE_CHOICE, QuestionType.NUMERICAL, QuestionType.THEORETICAL)


def plan_mix(types: list[QuestionType], earlier_tests: int) -> dict[QuestionType, int]:
    chosen = [t for t in TYPE_ORDER if t in set(types)]
    if not chosen:
        raise ValueError("at least one question type is needed")
    base, remainder = divmod(QUESTIONS_PER_TEST, len(chosen))
    counts = dict.fromkeys(chosen, base)
    for i in range(remainder):
        counts[chosen[(earlier_tests + i) % len(chosen)]] += 1
    return counts

"""Step 3, the checks every type shares (docs/test-pipeline.md §4 step 3, §9 point 3): the stem
must not be a near-duplicate of another question in this test or of an earlier test. "Near"
starts as normalized text (`normalize_stem`); upgrade only if repeats show up in testing."""

from app.domain.titles import normalize_stem


class DuplicateDetector:
    def __init__(self, earlier_stems: list[str]) -> None:
        self._earlier = {normalize_stem(s) for s in earlier_stems}
        self._taken: set[str] = set()

    def keep(self, stem: str) -> None:
        """Register a question that stays in this test."""
        self._taken.add(normalize_stem(stem))

    def reason(self, stem: str) -> str | None:
        key = normalize_stem(stem)
        if key in self._earlier:
            return "duplicate of a question in an earlier test"
        if key in self._taken:
            return "duplicate of another question in this test"
        return None

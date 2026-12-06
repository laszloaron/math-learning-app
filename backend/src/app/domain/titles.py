"""`match_key` (docs/explanation-pipeline.md §6): lowercase, trim, collapse whitespace, strip
punctuation. Exact match only; no fuzzy matching."""

import re
import unicodedata

_PUNCTUATION = re.compile(r"[^\w\s]", re.UNICODE)
_SPACES = re.compile(r"\s+")


def match_key(title: str) -> str:
    text = unicodedata.normalize("NFKC", title).casefold()
    # Dashes and other punctuation become spaces, so a name written with an en dash and the
    # same name written with a space get the same key.
    text = _PUNCTUATION.sub(" ", text).replace("_", " ")
    return _SPACES.sub(" ", text).strip()


def normalize_stem(stem: str) -> str:
    """For the near-duplicate check of test questions (test-pipeline.md §9 point 3: start with
    normalized text): the match key without LaTeX delimiters."""
    return match_key(stem.replace("$", " "))

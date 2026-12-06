"""Every structured-output model fits the strict-mode subset (backend.md §6.2, §7 step 2): the
same check the backend runs at startup. Importing the container registers every model."""

from pydantic import BaseModel

import app.container  # noqa: F401  (imports every pipeline, so every schema is registered)
from app.llm.schema import check_all, registered, strict_schema


def test_every_llm_schema_is_strict() -> None:
    names = set(registered())
    assert {
        "ValidationResult",
        "ConceptList",
        "GeneratedTest",
        "McCheck",
        "VideoPlan",
        "SceneDescription",
        "TopicSuggestions",
    } <= names
    check_all()


def test_strict_schema_has_no_open_objects() -> None:
    for name, model in registered().items():
        schema = strict_schema(model)
        assert schema.get("additionalProperties") is False, name


def test_a_field_named_like_a_dropped_keyword_survives() -> None:
    # Regression: `title` is dropped as a keyword, but a *field* called `title` must stay
    # (stage 0, the concept extractor and the video plan all have one).
    class Inner(BaseModel):
        title: str
        default: int

    class Outer(BaseModel):
        title: str
        items: list[Inner]

    schema = strict_schema(Outer)
    assert set(schema["properties"]) == {"title", "items"}
    assert set(schema["$defs"]["Inner"]["properties"]) == {"title", "default"}
    assert "title" not in schema  # the keyword itself is still dropped

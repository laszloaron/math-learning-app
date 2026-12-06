"""`ExplanationPipeline` (explanation-pipeline.md §3-§5): stage order, the one check-driven
retry, concept post-processing, resume from a saved stage. KaTeX runs for real (quickjs)."""

import pytest

from app.domain.enums import DetailLevel
from app.domain.errors import JobFailed
from app.jobs.context import JobContext, MemoryStageStore
from app.pipelines.explanation.checks import ExplanationChecker
from app.pipelines.explanation.pipeline import ExplanationPipeline
from app.pipelines.explanation.write import ExplanationWriter, TopicInput, clean_lesson
from app.pipelines.shared.concepts import ConceptExtractor
from app.prompts.library import PromptLibrary
from tests.fakes import FakeLLM, Script
from tests.lessons import refresh_lesson

DATA = TopicInput(title="Dot Product", detail_level=DetailLevel.REFRESH, user_prompt=None)
CONCEPTS = {
    "prerequisites": [
        {"title": "Vector", "reason": "The dot product takes two vectors."},
        {"title": "vector", "reason": "A duplicate by match key."},
        {"title": "Dot Product", "reason": "The topic itself."},
        {"title": "Summation Notation", "reason": "The formula is a sum."},
    ]
}


@pytest.fixture(scope="module")
def checker() -> ExplanationChecker:
    return ExplanationChecker()


def _pipeline(script: Script, checker: ExplanationChecker) -> ExplanationPipeline:
    prompts = PromptLibrary()
    return ExplanationPipeline(
        writer=ExplanationWriter(prompts),
        checker=checker,
        extractor=ConceptExtractor(prompts),
        writer_llm=FakeLLM("explanation.write", script),
        extractor_llm=FakeLLM("explanation.extract", script),
    )


def _ctx(store: MemoryStageStore | None = None) -> JobContext:
    store = store or MemoryStageStore()
    return JobContext(1, store, {})


def test_the_sample_lesson_passes_the_checks(checker: ExplanationChecker) -> None:
    assert checker.check(refresh_lesson(), DetailLevel.REFRESH).ok


def test_checks_name_the_problems(checker: ExplanationChecker) -> None:
    result = checker.check(refresh_lesson(drop="Example", bad_formula=True), DetailLevel.REFRESH)
    assert any('Missing section "## Example"' in e for e in result.errors)
    assert any("does not render in KaTeX" in e for e in result.errors)


async def test_happy_path_cleans_the_concepts(checker: ExplanationChecker) -> None:
    script = (
        Script().add("explanation.write", refresh_lesson()).add("explanation.extract", CONCEPTS)
    )
    result = await _pipeline(script, checker).run(DATA, [], _ctx())
    assert [c.title for c in result.prerequisites] == ["Vector", "Summation Notation"]
    assert script.left("explanation.write") == 0


async def test_one_check_driven_retry(checker: ExplanationChecker) -> None:
    script = (
        Script()
        .add("explanation.write", refresh_lesson(drop="Formulas"), refresh_lesson())
        .add("explanation.extract", {"prerequisites": []})
    )
    result = await _pipeline(script, checker).run(DATA, [], _ctx())
    assert "## Formulas" in result.markdown
    retry_prompt = script.prompts["explanation.write"][1]
    assert "Missing section" in retry_prompt.messages[-1].content


async def test_two_failed_checks_fail_the_job(checker: ExplanationChecker) -> None:
    script = Script().add(
        "explanation.write", refresh_lesson(drop="Formulas"), refresh_lesson(drop="Formulas")
    )
    with pytest.raises(JobFailed) as excinfo:
        await _pipeline(script, checker).run(DATA, [], _ctx())
    assert excinfo.value.kind == "checks_failed"


async def test_resume_skips_the_saved_lesson(checker: ExplanationChecker) -> None:
    store = MemoryStageStore()
    failing = (
        Script()
        .add("explanation.write", refresh_lesson())
        .add("explanation.extract", RuntimeError("provider down"))
    )
    with pytest.raises(RuntimeError):
        await _pipeline(failing, checker).run(DATA, [], JobContext(1, store, await store.load(1)))
    # Retry: only the extraction runs again.
    again = Script().add("explanation.extract", {"prerequisites": []})
    result = await _pipeline(again, checker).run(
        DATA, [], JobContext(1, store, await store.load(1))
    )
    assert result.markdown == clean_lesson(refresh_lesson())
    assert again.prompts["explanation.write"] == []

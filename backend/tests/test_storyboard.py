"""Step 2 narration pace (video-pipeline.md step 2): the prompt asks for 2-3 words per second;
code lengthens a step whose narration is faster than 3.5. Only a step that still doesn't fit
(10 s at most) or a scene outside its target goes back to the model."""

from app.domain.enums import DetailLevel
from app.pipelines.video.checks import StoryboardChecker, fit_narration
from app.pipelines.video.plan import PlannedScene, VideoInput, VideoPlan
from app.pipelines.video.state import SceneDescription
from app.pipelines.video.storyboard import SceneDescriber
from app.prompts.library import PromptLibrary
from tests.fakes import FakeLLM, FakeSandbox


def _scene(*steps: tuple[int, float]) -> SceneDescription:
    """Steps as (words of narration, duration)."""
    return SceneDescription.model_validate(
        {
            "steps": [
                {
                    "narration": " ".join(["word"] * words),
                    "duration": duration,
                    "add": [],
                    "change": [],
                    "remove": [],
                    "animation": "wait",
                    "focus": "none",
                }
                for words, duration in steps
            ]
        }
    )


def _entry(target: int) -> PlannedScene:
    return PlannedScene(
        title="Scene", goal="g", source_sections=[], visual_idea="v", target_duration=target
    )


def _durations(description: SceneDescription) -> list[float]:
    return [s.duration for s in description.steps]


def test_fast_narration_is_lengthened_to_the_next_half_second() -> None:
    # 15 words need 4.29 s -> 4.5; 14 words in 4 s is exactly 3.5 words/s and stays.
    assert _durations(fit_narration(_scene((15, 3.0), (14, 4.0)))) == [4.5, 4.0]


def test_slow_narration_is_not_changed() -> None:
    assert _durations(fit_narration(_scene((3, 6.0)))) == [6.0]


def test_lengthening_stops_at_the_longest_step() -> None:
    assert _durations(fit_narration(_scene((40, 6.0)))) == [10.0]


def test_only_narration_that_cannot_fit_is_an_error() -> None:
    checker = StoryboardChecker(FakeSandbox())
    fitted = fit_narration(_scene((40, 6.0), (13, 3.0)))
    errors = checker.static_errors(fitted, [], _entry(15))
    assert errors == [
        "Step 0: 40 words of narration in 10 s; at most 35 fit. "
        "Shorten the narration or split the step."
    ]


def test_a_scene_too_long_after_fitting_goes_back_to_the_model() -> None:
    checker = StoryboardChecker(FakeSandbox())
    fitted = fit_narration(_scene((24, 4.0), (24, 4.0)))  # 7 + 7 s for a 10 s target
    errors = checker.static_errors(fitted, [], _entry(10))
    assert errors == [
        "The step durations add up to 14 s; the scene's target is 10 s (within 10%): "
        "shorten the narration or drop steps."
    ]


async def test_describer_returns_the_fitted_storyboard_without_a_retry() -> None:
    llm = FakeLLM("video.storyboard").add(_scene((13, 3.0), (10, 5.5)))
    describer = SceneDescriber(PromptLibrary(), StoryboardChecker(FakeSandbox()))
    data = VideoInput(title="Dot product", detail_level=DetailLevel.REFRESH, explanation_md="x")
    plan = VideoPlan(running_example=None, scenes=[_entry(10)])
    result = await describer.describe(llm, data, plan, 0, [], [])
    assert _durations(result) == [4.0, 5.5]  # 13 words need 3.71 s
    assert len(llm.prompts) == 1

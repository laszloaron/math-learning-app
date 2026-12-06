"""Every LLM step: which model it uses and its generation settings.

Model roles (architecture.md §5, model selection table):
- `selected`: the learner's choice in the config panel, stored on the resource (B12);
- `small`: the *small tasks* default (validation, extraction, concept check, suggestions);
- `checking`: the *checking and grading* default (MC solver, theory checker, judge).

Settings are the pipeline docs' tables (explanation-pipeline.md §9, test-pipeline.md §8.1,
video-pipeline.md "Prompts"). The Q&A and suggestion steps have no table in the docs; their
values are recorded in backend.md §11.
"""

from dataclasses import dataclass
from typing import Literal

from app.llm.types import GenerationSettings

ModelRole = Literal["selected", "small", "checking"]


@dataclass(frozen=True)
class StepConfig:
    role: ModelRole
    settings: GenerationSettings


def _s(temperature: float, effort: str, max_tokens: int) -> GenerationSettings:
    return GenerationSettings(
        temperature=temperature,
        reasoning_effort=effort,  # type: ignore[arg-type]
        max_output_tokens=max_tokens,
    )


STEPS: dict[str, StepConfig] = {
    # explanation-pipeline.md §9
    "explanation.validate": StepConfig("small", _s(0, "minimal", 600)),
    "explanation.write": StepConfig("selected", _s(0.5, "low", 6000)),
    "explanation.extract": StepConfig("small", _s(0, "minimal", 1200)),
    # US-08 (backend.md §11)
    "topics.suggest": StepConfig("small", _s(0.7, "minimal", 600)),
    # test-pipeline.md §8.1 (max tokens: backend.md §11)
    "test.generate": StepConfig("selected", _s(0.7, "medium", 8000)),
    "test.repair": StepConfig("selected", _s(0.7, "medium", 8000)),
    "test.mc_solver": StepConfig("checking", _s(0, "low", 1500)),
    "test.theory_check": StepConfig("checking", _s(0, "low", 1000)),
    "test.judge": StepConfig("checking", _s(0, "low", 1000)),
    # video-pipeline.md "Prompts"
    "video.plan": StepConfig("selected", _s(0.7, "medium", 3000)),
    "video.storyboard": StepConfig("selected", _s(0.5, "medium", 4000)),
    "video.code": StepConfig("selected", _s(0.2, "medium", 6000)),
    "video.fix": StepConfig("selected", _s(0, "medium", 6000)),
    # Q&A (backend.md §11)
    "chat.answer": StepConfig("selected", _s(0.3, "low", 3000)),
    "chat.extract": StepConfig("small", _s(0, "minimal", 1200)),
}


def step_config(step: str) -> StepConfig:
    try:
        return STEPS[step]
    except KeyError:
        raise KeyError(f"unknown LLM step {step!r}") from None

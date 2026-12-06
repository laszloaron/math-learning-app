"""Code checks of the video pipeline (docs/video-pipeline.md steps 2 and 3).

`StoryboardChecker` (step 2): ids, allowed values (the schema's enums), at most 8 objects on
screen, step and scene durations, narration that fits its step and has no LaTeX, every formula
compiles (one `/manim/render-latex` call for the whole storyboard), plus the sandbox's size
limits so a storyboard it would refuse never reaches it. Before the checks, `fit_narration`
lengthens a step whose narration is too fast for it, so only a scene that still doesn't fit goes
back to the model.

`CodeChecker` (step 3): `ast.parse`, only the allowed imports, exactly one `GeneratedScene`
class, `self.step(k)` for k = 0..n-1 in order. `extract_code` takes the single ```python block.
"""

import ast
import math
import re
from dataclasses import dataclass

from app.pipelines.video.plan import PlannedScene
from app.pipelines.video.state import SceneDescription, SceneObject, StateError, StateTracker
from app.sandbox.client import SandboxClient

MAX_OBJECTS = 8
MIN_STEP_S, MAX_STEP_S = 1.5, 10.0
DURATION_TOLERANCE = 0.10
# Narration pace: the prompt asks for 2-3 words per second (a human speaks faster or slower
# within that). Code tolerates 0.5 more before it lengthens a step; a slower step is never
# rejected, it just shows its animation longer.
MAX_WORDS_PER_S = 3.5
PACE_STEP_S = 0.5  # a lengthened step is rounded up to this
MAX_STEPS = 40
MAX_ID = 64
MAX_CONTENT = 2000
MAX_PLACEMENT = 500
MAX_NARRATION = 1000
MAX_TEXT_WORDS = 8

_ID = re.compile(r"^[a-z][a-z0-9_]*$")
_LATEX_IN_NARRATION = re.compile(r"[$\\]|\^|_\{")
_FENCE = re.compile(r"```(?:python|py)?[ \t]*\n(.*?)```", re.S)

ALLOWED_IMPORTS = {"manim", "lesson", "numpy"}


def _objects(description: SceneDescription, start: list[SceneObject]) -> list[SceneObject]:
    found = list(start)
    for step in description.steps:
        found += step.add
    return found


def fit_narration(description: SceneDescription) -> SceneDescription:
    """Lengthen every step whose narration is faster than `MAX_WORDS_PER_S`, to the next
    `PACE_STEP_S` (at most `MAX_STEP_S`). The scene total is checked afterwards."""
    steps = []
    for step in description.steps:
        needed = len(step.narration.split()) / MAX_WORDS_PER_S
        if needed > step.duration:
            fitted = math.ceil(needed / PACE_STEP_S - 1e-9) * PACE_STEP_S
            step = step.model_copy(update={"duration": min(fitted, MAX_STEP_S)})
        steps.append(step)
    return description.model_copy(update={"steps": steps})


class StoryboardChecker:
    def __init__(self, sandbox: SandboxClient) -> None:
        self.sandbox = sandbox

    async def check(
        self, description: SceneDescription, start: list[SceneObject], plan_entry: PlannedScene
    ) -> list[str]:
        errors = self.static_errors(description, start, plan_entry)
        if errors:
            return errors  # fix the structure first; the LaTeX call is the slow part
        return await self.formula_errors(description, start)

    def static_errors(
        self, description: SceneDescription, start: list[SceneObject], plan_entry: PlannedScene
    ) -> list[str]:
        errors: list[str] = []
        steps = description.steps
        if not steps:
            return ["The scene has no steps."]
        if len(steps) > MAX_STEPS:
            errors.append(f"The scene has {len(steps)} steps; at most {MAX_STEPS} are allowed.")
        for k, step in enumerate(steps):
            ids = [o.id for o in step.add]
            if len(ids) != len(set(ids)):
                errors.append(f"Step {k} adds the same id twice.")
            for obj in step.add:
                errors += self._object_errors(k, obj)
            for change in step.change:
                if change.content is not None and len(change.content) > MAX_CONTENT:
                    errors.append(f'Step {k}: the new content of "{change.id}" is too long.')
                if change.placement is not None and len(change.placement) > MAX_PLACEMENT:
                    errors.append(f'Step {k}: the new placement of "{change.id}" is too long.')
            if not MIN_STEP_S <= step.duration <= MAX_STEP_S:
                errors.append(
                    f"Step {k} lasts {step.duration:g} s; each step must last "
                    f"{MIN_STEP_S:g}-{MAX_STEP_S:g} s."
                )
            words = len(step.narration.split())
            fit = math.floor(MAX_WORDS_PER_S * step.duration + 1e-9)
            if words > fit:
                errors.append(
                    f"Step {k}: {words} words of narration in {step.duration:g} s; "
                    f"at most {fit} fit. Shorten the narration or split the step."
                )
            if not step.narration.strip():
                errors.append(f"Step {k} has no narration.")
            if len(step.narration) > MAX_NARRATION:
                errors.append(f"Step {k}: the narration is too long.")
            latex = _LATEX_IN_NARRATION.search(step.narration)
            if latex:
                errors.append(
                    f"Step {k}: the narration contains LaTeX "
                    f'("{step.narration[max(0, latex.start() - 10) : latex.end() + 10]}"); '
                    "write it in words."
                )
        total = sum(s.duration for s in steps)
        target = plan_entry.target_duration
        if abs(total - target) > DURATION_TOLERANCE * target:
            fix = (
                "shorten the narration or drop steps" if total > target else "add or lengthen steps"
            )
            errors.append(
                f"The step durations add up to {total:g} s; the scene's target is {target} s "
                f"(within {int(DURATION_TOLERANCE * 100)}%): {fix}."
            )
        try:
            states = StateTracker.apply(start, steps)
        except StateError as exc:
            errors.append(str(exc))
        else:
            for k, state in enumerate(states):
                if len(state) > MAX_OBJECTS:
                    errors.append(
                        f"After step {k}, {len(state)} objects are on screen; at most "
                        f"{MAX_OBJECTS} are allowed."
                    )
        return errors

    @staticmethod
    def _object_errors(k: int, obj: SceneObject) -> list[str]:
        errors: list[str] = []
        if not _ID.match(obj.id) or len(obj.id) > MAX_ID:
            errors.append(f'Step {k}: the id "{obj.id[:40]}" must be short snake_case.')
        if len(obj.content) > MAX_CONTENT:
            errors.append(f'Step {k}: the content of "{obj.id}" is too long.')
        if len(obj.placement) > MAX_PLACEMENT:
            errors.append(f'Step {k}: the placement of "{obj.id}" is too long.')
        if obj.kind == "text" and len(obj.content.split()) > MAX_TEXT_WORDS:
            errors.append(
                f'Step {k}: the text "{obj.id}" has {len(obj.content.split())} words; '
                f"on-screen text has at most {MAX_TEXT_WORDS}."
            )
        return errors

    async def formula_errors(
        self, description: SceneDescription, start: list[SceneObject]
    ) -> list[str]:
        """Every formula compiles with Manim's MathTex (the `render_latex` idea)."""
        kinds = {o.id: o.kind for o in _objects(description, start)}
        formulas: list[tuple[int, str]] = []
        for k, step in enumerate(description.steps):
            formulas += [(k, o.content) for o in step.add if o.kind == "formula"]
            formulas += [
                (k, c.content)
                for c in step.change
                if c.content is not None and kinds.get(c.id) == "formula"
            ]
        unique = list(dict.fromkeys(tex for _, tex in formulas))
        if not unique:
            return []
        results = await self.sandbox.check_latex(unique)
        failed = {tex: r.error for tex, r in zip(unique, results, strict=False) if not r.ok}
        errors: list[str] = []
        for k, tex in formulas:
            if tex in failed:
                shown = tex if len(tex) <= 80 else tex[:77] + "..."
                errors.append(f'Step {k}: formula "{shown}" does not compile: "{failed[tex]}".')
                del failed[tex]
        return errors


@dataclass(frozen=True)
class CodeProblem:
    kind: str  # syntax | import (the V4 vocabulary)
    message: str


def extract_code(text: str) -> str | None:
    """The single ```python block; any other output shape is a syntax error (V3)."""
    blocks = _FENCE.findall(text)
    if len(blocks) != 1:
        return None
    return blocks[0].strip() + "\n"


class CodeChecker:
    @staticmethod
    def check(code: str, n_steps: int) -> CodeProblem | None:
        try:
            tree = ast.parse(code)
        except SyntaxError as exc:
            return CodeProblem("syntax", f"SyntaxError: {exc.msg}, line {exc.lineno}")
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] not in ALLOWED_IMPORTS:
                        return CodeProblem(
                            "import", f"import {alias.name} is not allowed, line {node.lineno}"
                        )
            elif isinstance(node, ast.ImportFrom):
                module = (node.module or "").split(".")[0]
                if node.level or module not in ALLOWED_IMPORTS:
                    return CodeProblem(
                        "import", f"from {node.module} import is not allowed, line {node.lineno}"
                    )
        classes = [n for n in tree.body if isinstance(n, ast.ClassDef)]
        scenes = [c for c in classes if c.name == "GeneratedScene"]
        if len(classes) != 1 or len(scenes) != 1:
            return CodeProblem(
                "syntax", "the file must define exactly one class, GeneratedScene(LessonScene)"
            )
        scene = scenes[0]
        if not any(isinstance(b, ast.Name) and b.id == "LessonScene" for b in scene.bases):
            return CodeProblem("syntax", "GeneratedScene must inherit from LessonScene")
        # ast.walk is breadth-first, so the calls are sorted back into source order.
        found: list[tuple[int, int, int]] = []
        for node in ast.walk(scene):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "step"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "self"
            ):
                arg = node.args[0] if node.args else None
                if not (isinstance(arg, ast.Constant) and type(arg.value) is int):
                    return CodeProblem(
                        "syntax",
                        f"self.step() needs a literal step number, line {node.lineno}",
                    )
                found.append((node.lineno, node.col_offset, arg.value))
        steps = [k for _, _, k in sorted(found)]
        if steps != list(range(n_steps)):
            return CodeProblem(
                "syntax",
                f"the scene must use `with self.step(k):` for k = 0..{n_steps - 1} in order; "
                f"found {steps}",
            )
        return None

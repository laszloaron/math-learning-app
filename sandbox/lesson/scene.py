"""`LessonScene`: the base class of every generated scene (docs/sandbox.md §7.3, video-pipeline.md
"Helper library contract").

It loads the storyboard the sandbox wrote (LESSON_STORYBOARD), keeps the id registry, runs the
checks of `with self.step(k):`, draws the subtitles, and writes `report.json` (LESSON_REPORT):
`{"ok": true, "step_end_times": [...]}` on success, or `{"ok": false, "error": {...}}` with the
first failure (a check, a Python exception, or memory) before the render stops.

Time is read from `Scene.time` (public: the time of the frames rendered so far; `wait()` is a
`play()` too), so no renderer internals are used (X5).
"""

import contextlib
import inspect
import json
import os
import traceback
from collections.abc import Callable, Generator
from pathlib import Path
from typing import Any

from manim import Animation, Mobject, ReplacementTransform, Scene, config

from lesson import storyboard as sb
from lesson.checks import check_layout, check_state, check_timing, family_ids, shown
from lesson.errors import LessonCheckError
from lesson.subtitles import make_subtitle

REPORT_ENV = "LESSON_REPORT"
TRACEBACK_CHARS = 2000


class LessonScene(Scene):
    """Base class of every generated scene. Use it like this:

        class GeneratedScene(LessonScene):
            def construct(self):
                axes = place(Axes(...), "left")        # the start state: add, no animation
                self.add(axes); self.reg("axes", axes)
                with self.step(0):                     # one block per storyboard step
                    v = Arrow(...)
                    self.play(GrowArrow(self.reg("v", v)), run_time=1.5)
                with self.step(1):
                    self.play(self.replace("v", Arrow(...)))
                    self.play(FadeOut(self.unreg("axes")))

    `with self.step(k):` checks after the step that the registered ids are exactly the
    storyboard's objects and are on screen, that they stay inside the safe area and out of the
    subtitle band, that no two texts or formulas overlap, and that the animations fit the step's
    duration. It draws the step's narration as a subtitle and pads the step to its duration.
    Never call self.wait() to fill time, never draw subtitles, and never animate
    `self.mobjects` as a whole (it contains the subtitle): use the registered objects.
    """

    # Class-level defaults: the error report must work even if setup() itself fails.
    _current: int | None = None
    _scene_file: Path = Path("scene.py")

    # --- lifecycle --------------------------------------------------------------------------

    def setup(self) -> None:
        super().setup()
        self._storyboard = sb.load()
        self._states = self._storyboard.states()
        self._kinds = self._storyboard.kinds()
        self._planned_ends = self._storyboard.end_times()
        self._registry: dict[str, Mobject] = {}
        self._current = None
        self._next = 0
        self._step_end_times: list[float] = []
        self._subtitle: Mobject | None = None
        self._scene_file = Path(inspect.getfile(type(self))).resolve()
        # Manager.render calls construct() inside its error handling; the end-of-scene check
        # must run there too, so it wraps the instance's construct.
        construct: Callable[[], None] = self.construct
        self.construct = lambda: self._construct_and_finish(construct)  # type: ignore[method-assign]

    def _construct_and_finish(self, construct: Callable[[], None]) -> None:
        construct()
        if self._next != len(self._states):
            raise LessonCheckError(
                "state",
                f"construct() ran {self._next} of the storyboard's {len(self._states)} steps; "
                f"write a `with self.step(k):` block for every k from 0 to "
                f"{len(self._states) - 1}",
                step=self._next if self._next < len(self._states) else None,
            )
        self._write_report({"ok": True, "step_end_times": self._step_end_times})

    def render(self, preview: bool = False) -> bool:
        try:
            return super().render(preview)
        except LessonCheckError as exc:
            if exc.step is None:
                exc.step = self._current
            self._write_report({"ok": False, "error": exc.to_report()})
            raise
        except MemoryError:
            self._write_report({"ok": False, "error": self._error("memory", "out of memory")})
            raise
        except Exception as exc:
            self._write_report({"ok": False, "error": self._runtime_error(exc)})
            raise

    # --- the id registry --------------------------------------------------------------------

    def reg(self, id: str, mob: Mobject) -> Mobject:
        """Register `mob` under its storyboard id and return it."""
        if not isinstance(mob, Mobject):
            raise LessonCheckError(
                "state", f"self.reg({id!r}, ...) needs a Mobject, got {type(mob).__name__}"
            )
        if id in self._registry:
            raise LessonCheckError(
                "state",
                f"{id!r} is already registered; use self.replace({id!r}, new) to swap it",
                ids=[id],
            )
        if id not in self._kinds:
            raise LessonCheckError(
                "state",
                f"{id!r} is not an id of this storyboard; ids: {', '.join(sorted(self._kinds))}",
                ids=[id],
            )
        self._registry[id] = mob
        return mob

    def get(self, id: str) -> Mobject:
        """The mobject registered under `id`."""
        if id not in self._registry:
            registered = ", ".join(sorted(self._registry)) or "none"
            raise LessonCheckError(
                "state", f"{id!r} is not registered; registered: {registered}", ids=[id]
            )
        return self._registry[id]

    def unreg(self, id: str) -> Mobject:
        """Unregister `id` and return its mobject, for the exit animation (e.g. FadeOut)."""
        mob = self.get(id)
        del self._registry[id]
        return mob

    def unreg_all(self) -> list[Mobject]:
        """Unregister every object and return them, e.g. `self.play(FadeOut(*self.unreg_all()))`."""
        mobs = list(self._registry.values())
        self._registry.clear()
        return mobs

    def replace(  # type: ignore[override]
        self,
        id: str | Mobject,
        new: Mobject,
        anim: Callable[..., Animation] = ReplacementTransform,
        **kw: Any,
    ) -> Animation | None:
        """Returns `anim(old, new, **kw)` (ReplacementTransform by default) and registers `new`
        under `id`. Play it: `self.play(self.replace("v", new_v))`."""
        # Called with two mobjects, this is Manim's own Scene.replace(old, new), which
        # ReplacementTransform calls internally when it finishes.
        if isinstance(id, Mobject):
            super().replace(id, new)
            return None
        old = self.get(id)
        self._registry[id] = new
        return anim(old, new, **kw)

    # --- steps ------------------------------------------------------------------------------

    def play(self, *args: Any, **kwargs: Any) -> None:
        if self._current is None:
            raise LessonCheckError(
                "state",
                "self.play() or self.wait() outside a `with self.step(k):` block; every "
                "animation belongs to a step, and the start state is shown with self.add()",
            )
        super().play(*args, **kwargs)

    @contextlib.contextmanager
    def step(self, k: int) -> Generator[None]:
        """Wrap the animations of storyboard step k (k = 0, 1, 2, ... in order)."""
        n = len(self._states)
        if self._current is not None:
            raise LessonCheckError(
                "state", f"self.step({k}) inside self.step({self._current}); steps can't nest"
            )
        if k != self._next:
            raise LessonCheckError(
                "state",
                f"steps out of order: self.step({k}) where step {self._next} is expected",
                step=k if 0 <= k < n else None,
            )
        if k >= n:
            raise LessonCheckError("state", f"the storyboard has only {n} steps (0 to {n - 1})")
        if k == 0:
            self._check_objects(None, set(self._storyboard.start()))

        step = self._storyboard.steps[k]
        self._current = k
        started = self.time
        self._show_subtitle(step.narration, step.duration)
        yield
        check_timing(k, self.time - started, step.duration)
        self._check_objects(k, set(self._states[k]))
        if self._subtitle is not None and not shown(self._subtitle, family_ids(self.mobjects)):
            raise LessonCheckError(
                "state",
                f"the subtitle was removed during step {k}; animate only registered objects, "
                "never self.mobjects as a whole",
                step=k,
            )
        remaining = self._planned_ends[k] - self.time
        if remaining >= 1 / config.frame_rate:
            self.wait(remaining)
        self._hide_subtitle()
        self._step_end_times.append(round(self.time, 4))
        self._current = None
        self._next = k + 1

    def _check_objects(self, step: int | None, expected: set[str]) -> None:
        check_state(step, self._registry, expected, family_ids(self.mobjects))
        check_layout(step, self._registry, self._kinds)

    def _show_subtitle(self, narration: str, duration: float) -> None:
        self._subtitle = make_subtitle(narration)
        super().add(self._subtitle)
        self.add_subcaption(narration, duration=duration)

    def _hide_subtitle(self) -> None:
        if self._subtitle is not None:
            super().remove(self._subtitle)
            self._subtitle = None

    # --- report -----------------------------------------------------------------------------

    def _write_report(self, report: dict[str, Any]) -> None:
        path = os.environ.get(REPORT_ENV)
        if path:
            Path(path).write_text(json.dumps(report), encoding="utf-8")

    def _error(self, kind: str, message: str, **extra: Any) -> dict[str, Any]:
        return {
            "kind": kind,
            "step": self._current,
            "ids": [],
            "message": message,
            "line": extra.get("line"),
            "traceback": extra.get("traceback"),
        }

    def _runtime_error(self, exc: BaseException) -> dict[str, Any]:
        """Keep the frames in the generated file (with their source line) and the innermost
        frame: where in its code, and what Manim complained about (docs/sandbox.md §6.2)."""
        frames = traceback.extract_tb(exc.__traceback__)
        own = [f for f in frames if Path(f.filename).resolve() == self._scene_file]
        kept = list(own)
        if frames and (not kept or frames[-1] is not kept[-1]):
            kept.append(frames[-1])
        lines = [
            f'File "{Path(f.filename).name}", line {f.lineno}, in {f.name}\n    {f.line or ""}'
            for f in kept
        ]
        message = f"{type(exc).__name__}: {exc}"
        text = "\n".join([*lines, message])
        if len(text) > TRACEBACK_CHARS:
            text = "…" + text[-(TRACEBACK_CHARS - 1) :]
        return self._error(
            "runtime",
            message[:TRACEBACK_CHARS],
            line=own[-1].lineno if own else None,
            traceback=text,
        )

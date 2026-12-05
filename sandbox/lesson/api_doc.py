"""Builds the `{{helper_api}}` text from the public docstrings, and `lesson_version`
(docs/sandbox.md §7.5). lesson_version = package version + the first 8 hex digits of the text's
SHA-256, so any change to the documented API changes the video's prompt_version.
"""

import hashlib
import inspect
import re
from functools import cache

import manim
import numpy as np

import lesson
from lesson.layout import ALIGNS, ZONE_NAMES

_SCENE_METHODS = ("reg", "get", "unreg", "unreg_all", "replace", "step")
# The contract's signature (video-pipeline.md); the real one also takes Manim's internal call.
_SIGNATURE_OVERRIDES = {
    "replace": "replace(id: str, new: Mobject, anim=ReplacementTransform, **kw)"
}
_DIRECTIONS = ("UP", "DOWN", "LEFT", "RIGHT", "UR", "UL", "DR", "DL", "ORIGIN")
_MODULE_PATH = re.compile(r"\b(?:[a-z_][a-z0-9_]*\.)+([A-Z]\w*)")

_INTRO = f"""\
from lesson import *   # after `from manim import *`

Zones for place() and the components' zone=: {", ".join(ZONE_NAMES)}.
Below "bottom" is the subtitle band; only the library draws there.
Aligns: {", ".join(ALIGNS)}.
Colors: COLORS["blue"], ... (the storyboard's color names).
Sizes: SIZES["small"], SIZES["medium"], SIZES["large"] are font sizes for Text and MathTex.
Text and MathTex default to the theme's font, white and medium size.
Components take color names (color="blue") and size names (size="small")."""


def _doc(obj: object) -> str:
    return inspect.cleandoc(inspect.getdoc(obj) or "")


class _Shown:
    """A default value shown by name (UR instead of array([1., 1., 0.]))."""

    def __init__(self, name: str) -> None:
        self.name = name

    def __repr__(self) -> str:
        return self.name


def _readable(param: inspect.Parameter) -> inspect.Parameter:
    default: object = param.default
    if isinstance(param.default, np.ndarray):
        vector = param.default
        default = next(
            (_Shown(n) for n in _DIRECTIONS if np.array_equal(vector, getattr(manim, n))), vector
        )
    elif inspect.isclass(param.default) and param.default is not inspect.Parameter.empty:
        default = _Shown(param.default.__name__)
    annotation = param.annotation
    if annotation is np.ndarray:
        annotation = inspect.Parameter.empty
    return param.replace(default=default, annotation=annotation)


def _signature(name: str, obj: object) -> str:
    if name in _SIGNATURE_OVERRIDES:
        return _SIGNATURE_OVERRIDES[name]
    try:
        target = obj.__init__ if inspect.isclass(obj) else obj  # type: ignore[misc]
        sig = inspect.signature(target)  # type: ignore[arg-type]
    except TypeError, ValueError:
        return name
    params = [_readable(p) for p in sig.parameters.values() if p.name != "self"]
    text = str(sig.replace(parameters=params, return_annotation=inspect.Signature.empty))
    # "manim.mobject.mobject.Mobject" -> "Mobject": module paths are noise in a prompt.
    return name + _MODULE_PATH.sub(r"\1", text)


def _indent(text: str, spaces: int) -> str:
    return text.replace("\n", "\n" + " " * spaces)


def _section(title: str, body: str) -> str:
    return f"## {title}\n{body}".rstrip()


def _public_methods(cls: type) -> list[str]:
    """Methods defined by the library itself (incl. its mixins), not those inherited from Manim."""
    out: list[str] = []
    seen: set[str] = set()
    for owner in cls.__mro__:
        if not owner.__module__.startswith("lesson."):
            continue
        for name, member in vars(owner).items():
            if name.startswith("_") or name in seen or not inspect.isfunction(member):
                continue
            seen.add(name)
            out.append(f"    .{_signature(name, member)}\n        {_indent(_doc(member), 8)}")
    return out


@cache
def build() -> str:
    parts = [_INTRO]
    scene = lesson.LessonScene
    methods: list[str] = []
    for name in _SCENE_METHODS:
        member = getattr(scene, name)
        methods.append(f"self.{_signature(name, member)}\n    {_indent(_doc(member), 4)}")
    parts.append(_section("class LessonScene(Scene)", _doc(scene) + "\n\n" + "\n".join(methods)))
    parts.append(_section(_signature("place", lesson.place), _doc(lesson.place)))
    for name in sorted(set(lesson.__all__) - {"LessonScene", "place", "COLORS", "SIZES"}):
        obj = getattr(lesson, name)
        body = _doc(obj)
        if inspect.isclass(obj):
            methods = _public_methods(obj)
            if methods:
                body += "\n" + "\n".join(methods)
        parts.append(_section(_signature(name, obj), body))
    return "\n\n".join(parts) + "\n"


@cache
def lesson_version() -> str:
    digest = hashlib.sha256(build().encode("utf-8")).hexdigest()[:8]
    return f"{lesson.__version__}+{digest}"

"""`PromptLibrary` (docs/backend.md §6.5 "Prompts"; explanation-pipeline.md §9, test-pipeline.md
§8.1, video-pipeline.md "Conventions").

Templates are files: `prompts/<pipeline>/<name>.system.md` and `<name>.user.md`. Syntax:

- `{{key}}`: a placeholder. The value is **escaped**: every `</` becomes `<\\/`, so data can't
  close the tag it is wrapped in (the prompt-injection defence). Pass `Raw(text)` for our own
  text (e.g. the detail-level block, the helper API).
- `{{#key}}...{{/key}}`: an optional section, kept only when `key` is set and not empty.
- `{{> name}}`: the content of `name.md` in the same pipeline folder (shared parts, e.g. the
  repair prompt = the generator prompt + the repair rules).

Each pipeline folder has a `manifest.toml` with its `version` and the sha256 of every template;
`tests/test_prompts.py` fails if a template changed without a version bump.
"""

import hashlib
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.llm.types import Message, Prompt

PROMPTS_DIR = Path(__file__).resolve().parent

_INCLUDE = re.compile(r"\{\{>\s*([\w.]+)\s*\}\}")
_SECTION = re.compile(r"\{\{#(\w+)\}\}(.*?)\{\{/\1\}\}", re.S)
_PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


@dataclass(frozen=True)
class Raw:
    """Text inserted as is (our own text, never learner or model output)."""

    text: str


class TemplateError(Exception):
    pass


def escape(value: str) -> str:
    return value.replace("</", "<\\/")


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


class PromptLibrary:
    def __init__(self, root: Path = PROMPTS_DIR) -> None:
        self.root = root
        self._cache: dict[tuple[str, str], str] = {}
        self._versions: dict[str, str] = {}

    def version(self, pipeline: str) -> str:
        if pipeline not in self._versions:
            manifest = tomllib.loads((self.root / pipeline / "manifest.toml").read_text("utf-8"))
            self._versions[pipeline] = str(manifest["version"])
        return self._versions[pipeline]

    def text(self, pipeline: str, name: str, **data: Any) -> str:
        """One template file rendered (e.g. a retry user message, the T1 explain message)."""
        return self._fill(self._load(pipeline, name), data)

    def render(self, pipeline: str, name: str, **data: Any) -> Prompt:
        system = self._fill(self._load(pipeline, f"{name}.system"), data)
        user = self._fill(self._load(pipeline, f"{name}.user"), data)
        return Prompt(
            system=system,
            messages=[Message(role="user", content=user)],
            version=self.version(pipeline),
        )

    def _load(self, pipeline: str, name: str) -> str:
        key = (pipeline, name)
        if key not in self._cache:
            path = self.root / pipeline / f"{name}.md"
            if not path.is_file():
                raise TemplateError(f"no template {pipeline}/{name}.md")
            text = path.read_text("utf-8").replace("\r\n", "\n")
            # Includes first (one level is enough; an include may not include itself).
            text = _INCLUDE.sub(lambda m: self._load(pipeline, m.group(1)).rstrip("\n"), text)
            self._cache[key] = text
        return self._cache[key]

    @staticmethod
    def _fill(template: str, data: dict[str, Any]) -> str:
        def section(match: re.Match[str]) -> str:
            value = data.get(match.group(1))
            return match.group(2) if _present(value) else ""

        text = _SECTION.sub(section, template)

        def placeholder(match: re.Match[str]) -> str:
            key = match.group(1)
            if key not in data:
                raise TemplateError(f"missing value for {{{{{key}}}}}")
            value = data[key]
            if isinstance(value, Raw):
                return value.text
            return escape("" if value is None else str(value))

        return _PLACEHOLDER.sub(placeholder, text)


def _present(value: Any) -> bool:
    if isinstance(value, Raw):
        return bool(value.text.strip())
    if isinstance(value, str):
        return bool(value.strip())
    return value is not None and value != [] and value != {}


def manifest_hashes(pipeline_dir: Path) -> dict[str, str]:
    """The current hashes of a pipeline's templates (used by the test and to write manifests)."""
    return {p.name: file_hash(p) for p in sorted(pipeline_dir.glob("*.md"))}

# sandbox

Runs **all LLM-written code**: test solutions (`/python/run`), formula checks, Manim scene renders, video assembly. Owns the `lesson` helper library the generated scenes use. Stateless: no database, no volume, no secret.

**Detailed plan:** [docs/sandbox.md](../docs/sandbox.md), build order §11; overall order: [docs/implementation-plan.md](../docs/implementation-plan.md) step 3.

## Read before
| Task | Doc sections |
|---|---|
| Endpoints, error format | sandbox.md §3; architecture.md §4 |
| Process runner, limits | sandbox.md §2 (X1, X2, X8), §4 |
| Scene render, error reports | sandbox.md §6; video-pipeline.md V4 |
| `lesson` library | sandbox.md §7; video-pipeline.md "Helper library contract" |
| Container settings | sandbox.md §8 |
| What the implementation decided | sandbox.md §13 |
| Manim API (0.22.x) | `.claude/skills/manim/` |

## Commands
- `uv sync` (also installs Manim locally, group `image`, for type checking)
- `uv run ruff check . && uv run ruff format --check . && uv run pyright` · `uv run pytest` (fast tests only on Windows/macOS)
- Whole suite in the real image (markers `linux`, `render`, `container`): `docker compose -f compose.yaml -f compose.test.yaml run --rm sandbox-test` (from the repo root)
- After changing dependencies: `uv lock && uv export --no-dev --no-group image --no-emit-project -o requirements.lock && uv export --only-group test --no-emit-project -o requirements-test.lock`

## Hard rules
- **The container is the security boundary**, not code checks; AST checks only give clear errors (X1).
- Every run is a child process in its own temp dir with a timeout; on timeout or disconnect the whole process group is killed (X2).
- Failing generated code is `200 {"ok": false, "error": …}`; HTTP errors mean the sandbox failed (X3).
- No shared caches, no files kept after a request (X6, D8).
- Manim is pinned to **0.22.1**; configure renders by CLI flags, never inside the scene (X4).
- Python is **3.14**, the base image's; locked for another version, the image build fails (sandbox.md §8).
- Scenes run with `python -I`; `lesson` is importable through a `.pth` file (sandbox.md §8).
- Never give the sandbox a secret or a volume (compose: no `env_file`).
- `lesson` changes change `lesson_version` (the hash of `{{helper_api}}`); keep docstrings prompt-ready, and keep `tests/scenes/` (golden scenes, written like generated code) passing.

## Status
Implementation-plan step 3 done and tested in the real image (195 tests pass; results in the plan's step 3 joint test list). Renders kept by the test container land in `sandbox/test-output/` (git-ignored).

# backend

FastAPI app: the public API, LLM pipelines, background jobs, SQLite, accounts and API keys. The only service the browser talks to and the only one that calls the LLM.

**Detailed plan:** [docs/backend.md](../docs/backend.md); build order: [docs/implementation-plan.md](../docs/implementation-plan.md) step 4. Read [docs/architecture.md](../docs/architecture.md) first.

## Read before
| Task | Doc sections |
|---|---|
| Tables, views, migrations | backend.md §2–§4 |
| Layers, classes, services | backend.md §5–§6; architecture.md §5 |
| LLM provider, keys, model choice, status | architecture.md §5; backend.md §6.2 |
| Public API | architecture.md §6; backend.md §6.7 |
| A pipeline | explanation-pipeline.md, test-pipeline.md, video-pipeline.md |
| Sandbox calls | sandbox.md §3, §10 |
| Behaviour | user_stories.md |

## Commands
- `uv sync` · `uv run ruff check . && uv run ruff format --check . && uv run pyright`
- `uv run pytest` (fakes only, never a real model)
- Dev server: via `compose.dev.yaml` (root README).

## Hard rules
- Layers point down only: `api → services → pipelines → llm / sandbox`; `domain/` is pure (backend.md §6.1).
- Every read of learner data takes `user_id`; another learner's object is `404` (B10).
- No transaction is held across an LLM or sandbox call (B6). Pipelines don't touch the database (B7).
- Only services change status fields, start jobs and publish events, after the commit (backend.md §6.3, §6.6).
- Derived state lives in views, not stored columns (B2, B3).
- Keys, passwords, tokens and learner content are never logged or returned (B13; architecture.md §5 "Data rules").
- All LLM output is validated with Pydantic before it is stored. Schemas stay in OpenAI's strict subset (architecture.md §5).
- Prompts are versioned template files; a change bumps `prompt_version` (backend.md §6.5).
- `APP_ENV` defaults to `production`; production refuses dev switches (backend.md §7).

## Where things are
- Wiring: `container.py` (`AppContainer`, registers a `JobHandler` per job kind), `main.py` (lifespan, backend.md §7), `cli.py` (owner commands).
- Prompts: `src/app/prompts/<pipeline>/*.md` + `manifest.toml`. Changing a template → bump `version`, update its hash (`tests/test_prompts.py` fails otherwise).
- KaTeX 0.19.1 is vendored in `pipelines/explanation/katex/` and run in `quickjs`; the frontend pins the same version.
- Tests: `tests/fakes.py` (`FakeFactory`, `FakeLLM`, `FakeSandbox`), `tests/conftest.py` (migrated temp DB, container with fakes, API client). The isolation test is generated from the OpenAPI routes: a new route with a body needs an example in `tests/test_isolation.py`.
- `openapi.json`: export after an API change (`create_app().openapi()`); the frontend's `gen:api:file` reads it.
- Logging: `logs.py` (metadata only, never learner content; tracebacks hide exception messages outside development; backend.md §11).
- Choices made while implementing: backend.md §11.

## Status
Step 4 written (2026-12-06): every table, view, service and endpoint of backend.md / architecture.md §6; static checks clean; `uv run pytest` 203 passed; stack, CLI and the manual run against the shim tested. Job limits and times measured under load (item 7, all fit); the storyboard pace window (item 6) is confirmed with one video (joint test list in docs/implementation-plan.md).

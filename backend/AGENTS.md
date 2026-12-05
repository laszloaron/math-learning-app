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

## Status
Chassis only (implementation-plan step 1): `config.py`, stub `GET /api/health`, empty packages, `config/models.toml`, Alembic setup. `quickjs` is added in step 4.5.

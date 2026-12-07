# Math Learning App

Learn the math behind machine learning: pick a topic and get a written explanation, its prerequisite topics, an optional short animated video (Manim, with subtitles), practice and exam tests, and a side chat for questions.

- **Hosted, invite-only:** the owner sends you an invite link; you create an account with it.
- **Your own API key:** you add your own OpenAI API key in the settings, and every generation is paid from your account. Use a separate key with a spending limit.
- **You choose the models:** each generation panel has a model dropdown.

**Status:** steps 1–3 of [docs/implementation-plan.md](docs/implementation-plan.md) done and tested (chassis, llm-shim, sandbox). Step 4 (backend) is written; its test suite, the stack, the admin CLI and a manual run against the LLM shim and the explanation evaluation set are tested; prompt tuning is open (joint test list in the plan). Step 5 (frontend) is written; its test suite, `npm run build` and the `web` image pass. The browser walkthrough is open.

## Layout

| Folder | What | Runs in |
|---|---|---|
| [frontend/](frontend/) | React + TypeScript + Vite; built into the `web` image (Caddy) | `web` container |
| [backend/](backend/) | FastAPI, pipelines, jobs, SQLite, accounts, API keys | `backend` container |
| [sandbox/](sandbox/) | Runs all generated code (Manim, numerical solutions); no internet | `sandbox` container |
| [llm-shim/](llm-shim/) | Dev only: OpenAI-compatible wrapper around the Claude Code CLI | the developer's machine |

Each folder has an `AGENTS.md` with its rules and the doc sections to read. Design docs: [docs/](docs/), starting with [docs/architecture.md](docs/architecture.md). How the app was built with AI agents, and the lessons learned: [docs/experience.md](docs/experience.md).

## Development

1. `cp .env.example .env` and set `SHIM_API_KEY` (at least 32 characters).
2. Start the shim on the host: `cd llm-shim && uv run shim` (needs a logged-in `claude` CLI; listens on `127.0.0.1:8001`).
3. Start the stack: `docker compose -f compose.yaml -f compose.dev.yaml up --build`.
   - Backend with `uvicorn --reload` on `127.0.0.1:8000`, sandbox, and the built `web` on `127.0.0.1:8080`.
4. Frontend with hot reload: `cd frontend && npm install && npm run dev` (Vite proxies `/api` and `/media` to `localhost:8000`).
5. Stop docker with `docker compose -f compose.yaml -f compose.dev.yaml down` 

Details (the dev learner's `claude-shim` key, OpenAI keys in dev, Windows file watching): [docs/architecture.md](docs/architecture.md) §9.

## Production

On the VPS: `cp .env.example .env`, set `SITE_ADDRESS` and `APP_ENCRYPTION_KEY`, then `docker compose up -d --build`. `APP_ENV` defaults to `production`. Full steps, admin commands and backups: [docs/architecture.md](docs/architecture.md) §9. Release only after the joint local testing ([docs/implementation-plan.md](docs/implementation-plan.md)).

## Checks

- Python services (`backend/`, `sandbox/`, `llm-shim/`): `uv sync`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run pytest`.
- Sandbox, whole suite in its real image (renders, isolation): `docker compose -f compose.yaml -f compose.test.yaml run --rm sandbox-test`.
- Frontend: `npm run lint`, `npm test`.

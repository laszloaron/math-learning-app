# Math Learning App

Learn the math behind machine learning: pick a topic and get a written explanation, its prerequisite topics, an optional short animated video (Manim, with subtitles), practice and exam tests, and a side chat for questions.

- **Hosted, invite-only:** the owner sends you an invite link; you create an account with it.
- **Your own API key:** you add your own OpenAI API key in the settings, and every generation is paid from your account. Use a separate key with a spending limit.
- **You choose the models:** each generation panel has a model dropdown.

## Main features

- **New topic:** give a topic title and a detail level (*Refresh* or *From the beginning*); the app checks the topic (and asks you to clarify a vague one), then lists its prerequisites. Once you mark them as known or learn them as their own topics, the written explanation (Markdown with LaTeX math) is unlocked.
- **Video:** an optional short Manim video for the topic. The LLM plans a storyboard, writes the code scene by scene, and the sandbox renders it, retrying a scene on errors; the finished video has subtitles, and you can keep working while it is generated.
- **Test:** choose the question types (multiple choice, numerical, theoretical) and the mode: *Practice* (open next to the topic) or *Exam* (everything else hidden). Numerical answer keys are checked by running code in the sandbox, and every answer is graded as correct or wrong (theoretical ones by the LLM); *Explain* on a question asks about it in the Q&A panel.
- **Ask:** a side chat per topic for questions about the explanation. If an answer would build on concepts you may not know, it first lists them, so you can open them as new topics or just continue.

## Layout

| Folder | What | Runs in |
|---|---|---|
| [frontend/](frontend/) | React + TypeScript + Vite; built into the `web` image (Caddy) | `web` container |
| [backend/](backend/) | FastAPI, pipelines, jobs, SQLite, accounts, API keys | `backend` container |
| [sandbox/](sandbox/) | Runs all generated code (Manim, numerical solutions); no internet | `sandbox` container |
| [llm-shim/](llm-shim/) | Dev only: OpenAI-compatible wrapper around the Claude Code CLI | the developer's machine |

Each folder has an `AGENTS.md` with its rules and the doc sections to read. Design docs: [docs/](docs/), starting with [docs/architecture.md](docs/architecture.md). How the app was built with AI agents, and the lessons learned: [docs/experience.md](docs/experience.md).

## Development

Running the app locally needs an LLM. You can use either:
- **your own Claude subscription through `llm-shim`** (no per-call cost; see below), or
- **your own OpenAI API key** (paid per call): skip steps 2 and 5, and save the OpenAI key in the settings instead.

**What `llm-shim` is:** a small local server that wraps the Claude Code CLI as an OpenAI-compatible API (`/v1/chat/completions`, `/v1/models`). The backend talks to it with the same code it uses for OpenAI, so in development every generation runs on your Claude subscription. It runs on your machine (not in Docker), answers only on loopback and only with the `SHIM_API_KEY` bearer key, and is never deployed. Each person uses their own subscription; never share it. Design: [docs/llm-shim.md](docs/llm-shim.md).

**Needs:** Docker, [uv](https://docs.astral.sh/uv/), and the Claude Code CLI installed and logged in (run `claude` once) with a Claude subscription. A video takes many calls, so it uses up the subscription's limits quickly.

1. `cp .env.example .env` and set `SHIM_API_KEY` to a random value of at least 32 characters (e.g. `cd llm-shim && uv run python -c "import secrets; print(secrets.token_urlsafe(32))"`). **Linux:** also set `SHIM_HOST=172.17.0.1`.
2. Start the shim on the host: `cd llm-shim && uv run shim` (reads the root `.env`, listens on `127.0.0.1:8001`).
3. Start the stack: `docker compose -f compose.yaml -f compose.dev.yaml up --build`.
   - Backend with `uvicorn --reload` on `127.0.0.1:8000`, sandbox, and the built `web` on `http://127.0.0.1:8080`. The dev override turns on the `claude-shim` provider.
4. Create an invite: `docker compose exec backend python -m app.cli create-invite`. It prints a link with the production domain from `.env`; in dev open `http://127.0.0.1:8080/register?invite=<code>` with the code from that link, and create your account.
5. In the settings, save your `SHIM_API_KEY` as the API key with the provider `claude-shim`. The model dropdowns then offer `haiku`, `sonnet` and `opus`.
6. Optional, frontend with hot reload: `cd frontend && npm install && npm run dev` (Vite proxies `/api` and `/media` to `localhost:8000`).
7. Stop with `docker compose -f compose.yaml -f compose.dev.yaml down` (your data stays in the Docker volumes).

Details (OpenAI keys in dev, Windows file watching): [docs/architecture.md](docs/architecture.md) §9.

## Production (Original plan)

On the VPS: `cp .env.example .env`, set `SITE_ADDRESS` and `APP_ENCRYPTION_KEY`, then `docker compose up -d --build`. `APP_ENV` defaults to `production`. Full steps, admin commands and backups: [docs/architecture.md](docs/architecture.md) §9. Release only after the joint local testing ([docs/implementation-plan.md](docs/implementation-plan.md)).

## Checks

- Python services (`backend/`, `sandbox/`, `llm-shim/`): `uv sync`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run pytest`.
- Sandbox, whole suite in its real image (renders, isolation): `docker compose -f compose.yaml -f compose.test.yaml run --rm sandbox-test`.
- Frontend: `npm run lint`, `npm test`.

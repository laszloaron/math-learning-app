# Math Learning App

An app that explains math topics (focus: the math of ML) as text and optional short Manim videos, suggests prerequisite topics, generates tests, and has a side chat for questions. The original idea and requirements are in `../microlessons_agent.txt`.

It is a **hosted web app** on one server (Hostinger VPS, Docker Compose, Caddy with HTTPS). Learners join with an invite link from the owner (no public sign-up) and use **their own LLM API key** (OpenAI in v1), stored encrypted on the server. Every learner sees only their own data. In development, the Claude Code CLI stands in for OpenAI through `llm-shim`, an OpenAI-compatible wrapper on the developer's machine; it is never deployed.

## Structure (see `docs/architecture.md` §8)
Each service folder has its own `AGENTS.md` (rules, commands, which doc sections to read); read it before working in that folder.
- `frontend/` ([AGENTS.md](frontend/AGENTS.md)): React + TypeScript + Vite, served by Caddy in the `web` container (`Dockerfile`, `Caddyfile`).
- `backend/` ([AGENTS.md](backend/AGENTS.md)): FastAPI, pipelines, background jobs, SQLite, accounts and API keys. The only service the browser talks to, and the only one that calls the LLM (through the `openai` SDK). The model catalog is `backend/config/models.toml`.
- `sandbox/` ([AGENTS.md](sandbox/AGENTS.md)): runs all generated code (Manim scenes, numerical test solutions) with no internet access and no shared volume. Owns the `lesson` helper library.
- `llm-shim/` ([AGENTS.md](llm-shim/AGENTS.md)): dev only, runs on the host. OpenAI-compatible API (`/v1/chat/completions`, `/v1/models`) around the Claude Code CLI. No prompts or business logic here.
- Root: `compose.yaml` (production), `compose.dev.yaml` (dev override), `compose.test.yaml` (sandbox tests in the real image), `.env.example`, `README.md` (how to run).

## Docs
- `docs/implementation-plan.md`: the build order in 5 steps (chassis, llm-shim, sandbox, backend, frontend), each substep with its Spec sections, goal and "done when", plus the review gates. Rules: the docs are the spec; no LLM calls and no test runs during implementation (testing is done together with the user afterwards). Read it before starting any implementation work.
- `docs/architecture.md`: system architecture (decided for v1): decisions, containers and network, the dev shim, the sandbox, backend layers, LLM provider, model catalog and model selection, API keys, LLM status, public API, frontend rules, folder structure, how to deploy and develop. Read it before any code work.
- `docs/backend.md`: backend design (DRAFT): database tables and views, SQLite setup, accounts/invites/keys, classes and how they connect (LLM layer, jobs, pipelines, services), startup, testing. Read it before any backend code.
- `docs/llm-shim.md`: llm-shim design (DRAFT): API subset, CLI flags and prompt mapping, error mapping to OpenAI statuses, protection of the subscription, pinned CLI JSON fields, tests. Read it before working on `llm-shim/` or the backend's provider in dev.
- `docs/sandbox.md`: sandbox design (DRAFT): endpoints, process isolation and limits, Python runs, LaTeX check, scene rendering and error reports, the `lesson` helper library, container settings, tests. Read it before working on `sandbox/` or the video/test pipelines' sandbox calls.
- `docs/frontend.md`: frontend design (DRAFT): routes and layouts, folder structure and import rules, data and behaviour hooks, reusable components, client state, SSE → cache mapping, styling tokens, testing; §12 lists the API/doc changes it asks for. Read it before any frontend code.
- `docs/user_stories.md`: user stories (DRAFT) and the decided assumptions about app behaviour. Read it before any UI or feature work.
- `docs/explanation-pipeline.md`: explanation generation (DRAFT): topic validation, explanation, checks, prerequisite extraction, title matching, data model. Read it before working on topics, explanations or prerequisites. Its concept extractor is meant to be reused by the Q&A panel.
- `docs/test-pipeline.md`: test generation and evaluation (DRAFT): question schema, one-shot generation, answer-key checks (sandbox, solver), grading, test states. Read it before working on tests.
- `docs/video-pipeline.md`: video generation (DRAFT, re-checked against the other docs; the V5 visual review is not in v1): algorithm, workflow diagram, prompts V1–V5, helper library contract. Read it before working on anything video-related.

## Skills
- `.claude/skills/manim/`: Manim CE skill for Claude Code (from `github.com/awesome-skills/manim-skill`, commit `f8479fa`, MIT; only `SKILL.md`, `references/`, `examples/`, `scripts/video_inspection.py`, `LICENSE` copied; security-reviewed 2026-12-05, nothing suspicious). Targets **Manim CE 0.22.x**, the sandbox image is pinned to the same version (`docs/architecture.md` §2, §10). Use it when writing or debugging Manim code: the `lesson` helper library in `sandbox/`, and the condensed `{{manim_guide}}` for the video prompts (`docs/video-pipeline.md`). It is a development aid only: the app's runtime pipeline never loads it; the generated code is steered by the prompts and the helper API.

## Where model choices live
- Which steps use the learner's selected model and which use the defaults: `docs/architecture.md` §5 (model selection table).
- Generation settings per step (temperature or reasoning effort, output limits): the "Prompts" section of each pipeline doc.

## Status
Architecture decided (hosted, bring-your-own-key, invite-only). `docs/implementation-plan.md` step 1 (chassis) done and tested; step 2 (llm-shim) done and tested (joint test list in the plan); step 3 (sandbox) done and tested (joint test list in the plan), waiting for the user's look at the golden renders and sign-off. Step 4 (backend) written 2026-12-06; joint test items 1–7 (suite: 203 passed, stack, CLI, KaTeX, manual run with one video, explanation evaluation set) pass; job limits fit under load (two videos plus an explanation and a test); storyboard pace window applied (2–3 words/s asked, up to 3.5 tolerated, code fits faster steps), confirmed with one video (ready, 6 scenes, 2 storyboard retries); *from the beginning* target lowered to 900–1800 words; signed off by the user 2026-12-06. Step 5 (frontend) in progress: 5.1–5.9 written and reviewed 2026-12-07; frontend suite 73 passed (2026-12-07); next the build and the browser walkthrough, then the user's sign-off, API types generated from `backend/openapi.json`.

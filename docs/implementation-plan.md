# Implementation plan

> **Status:** step 1 done and tested 2026-12-05. Step 2 (llm-shim) done 2026-12-05: written and its joint test list run (all passed). Step 3 (sandbox) done 2026-12-05: written and its joint test list run (all passed after fixes); **signed off by the user 2026-12-06** (the golden renders not looked at separately: real videos of the `lesson` library were seen instead). Step 4 (backend) written 2026-12-06, OpenAPI schema exported to `backend/openapi.json`; joint test items 1–6 run (suite, stack, CLI, KaTeX, manual run with one video, the explanation evaluation set: all pass after 8 bug fixes; the prompt findings are applied: storyboard pace window, *from the beginning* target 900–1800 words); item 7 (job times) run: all limits fit; item 8 (OpenAI keys, costs money) deferred to later; **signed off by the user 2026-12-06**. Step 5 (frontend) started 2026-12-06; 5.1–5.9 written and reviewed 2026-12-07 (static checks clean, tests written, not run); waiting for the joint testing and the user's sign-off. Builds the design in [architecture.md](architecture.md) and the service docs. Mark a substep `[x]` when its "Done when" holds.

## Order and why

| # | Step | Why at this place |
|---|---|---|
| 1 | Chassis | Every later step needs the folders, the build files and the tooling. Fixing the container layout (networks, volumes, hardening) first means it is part of the code from day one, not bolted on. |
| 2 | llm-shim | The smallest service, and the dev LLM of the backend. Its code is written early so the joint testing can start with it (architecture.md §12). |
| 3 | sandbox | The backend's test and video pipelines call it, and its `lesson` library is the biggest technical risk. It doesn't depend on the backend. |
| 4 | backend | Uses the shim's API (dev) and the sandbox's API. Produces the OpenAPI contract the frontend is generated from. |
| 5 | frontend | Its API types are generated from the backend's OpenAPI schema, so it comes last. |

Inside steps 4 and 5 the features follow the dependency chain: accounts → LLM access → topics/explanation → tests → Q&A → video (video last: it needs everything else).

### Where the detailed plans are

| Part | Detailed plan (what and how to build) | Its own build order | Cross-cutting docs |
|---|---|---|---|
| Whole system | [architecture.md](architecture.md) | §9 (running) | [user_stories.md](user_stories.md) |
| llm-shim | [llm-shim.md](llm-shim.md) | §9 | architecture.md §3 |
| sandbox | [sandbox.md](sandbox.md) | §11 | [video-pipeline.md](video-pipeline.md) (helper contract), [test-pipeline.md](test-pipeline.md) §8.2 |
| backend | [backend.md](backend.md) | this plan, step 4 | architecture.md §5–§6, [explanation-pipeline.md](explanation-pipeline.md), [test-pipeline.md](test-pipeline.md), [video-pipeline.md](video-pipeline.md) |
| frontend | [frontend.md](frontend.md) | §13 | architecture.md §6–§7 |

## Rules for every step

- **The docs are the specification; this plan is only the order and the checks.** Every step names its detailed plan, and every substep has a **Spec** line with the doc sections to read first. Implement what those sections say. If a section is unclear or wrong, stop and fix the doc first (with the user); don't improvise in code.
- **Before a substep:** read its Spec sections and the service's `AGENTS.md`. Read [architecture.md](architecture.md) before any code work.
- **No LLM is called during implementation.** The Claude CLI must never be run (the developer will be logged out), and no OpenAI request is made.
- **Nothing is tested or started during implementation.** Tests are *written* as the docs require (they are part of the deliverable), but not run; no `docker build` / `compose up`, no server start. All of that happens in the **joint local testing** after step 5, together with the user.
- **Allowed commands:** installing and locking dependencies (`uv lock`, `uv sync`, `uv export`, `npm install`), exporting the backend's OpenAPI schema (import the app, write `openapi.json`; no server, no database, no LLM), and static checks (`ruff`, `pyright`, `eslint`, `tsc --noEmit`, `prettier`).
- **Done when** of a substep = the code and its tests for the Spec sections are written, and the static checks are clean.
- **A deviation from a doc is fixed in the doc in the same substep.** The docs stay the source of truth.
- **Each step ends with a review gate:** a read-through of the step's code against its Spec sections (nothing is run), the service's `AGENTS.md` still correct and short, and the step's "test together" items added to the joint test list. The user signs off before the next step starts.
- Commits only when the user asks.

---

## Step 1 – Chassis

**Goal:** the four service folders exist with their `AGENTS.md`, Dockerfiles, compose and config files as architecture.md describes; every service has a minimal entry point (a stub health endpoint, the shim's startup checks), so the joint testing can start the stack. **No business logic.**

**Detailed plan:** [architecture.md](architecture.md) §2 (containers, networks, volumes), §8 (folder structure), §9 (running), §10 (libraries); plus the layout and container sections of each service doc below.

### [x] 1.1 Root files
- **Spec:** [architecture.md](architecture.md) §2, §8, §9; [sandbox.md](sandbox.md) §8 (compose settings of the sandbox); [llm-shim.md](llm-shim.md) §6 (reaching the shim from the container).
- **Goal:** the compose setup of architecture.md §2 and §9 exists.
- **Tasks:** `README.md` (how to run dev/prod, links to docs), `.gitignore`, `.env.example` (`APP_ENV`, `APP_ENCRYPTION_KEY`, `SITE_ADDRESS`, limits, `SHIM_API_KEY`), `compose.yaml` (services `web`, `backend`, `sandbox`; networks `app` and `sandbox_net` with `internal: true`; volumes `data`, `media`, `caddy_data`; only `web` publishes 80/443; sandbox hardening from sandbox.md §8: `read_only`, `tmpfs /tmp`, `cap_drop`, `no-new-privileges`, limits, `init`, no env; healthchecks), `compose.dev.yaml` (`APP_ENV=development`, `ENABLE_DEV_SHIM=true`, bind mounts, `uvicorn --reload`, `WATCHFILES_FORCE_POLLING=true`, `127.0.0.1:8080` web and `127.0.0.1:8000` backend, `extra_hosts: host.docker.internal:host-gateway`).
- **Done when:** the files exist and match architecture.md §2 tables (ports, networks, volumes) line by line.

### [x] 1.2 backend chassis
- **Spec:** [backend.md](backend.md) §5 (package layout), §7 (startup rules); [architecture.md](architecture.md) §5 (model catalog fields), §10.
- **Goal:** the backend package with the folder layout of backend.md §5.
- **Tasks:** `pyproject.toml` + `uv.lock` (libraries of architecture.md §10; dev: `pytest`, `pytest-asyncio`, `respx`, `ruff`, `pyright`), `Dockerfile` (Python 3.12 slim, uv), empty packages of backend.md §5, `main.py` with a `GET /api/health` stub, `config.py` (`Settings` with `APP_ENV` default `production` and the refuse-to-start rules of backend.md §7), `config/models.toml` with the catalog fields of architecture.md §5 (the `claude-shim` entries from llm-shim.md §7; OpenAI entries with `TODO` prices), Alembic init with `render_as_batch=True`, a health test and a refuse-to-start test.
- **Done when:** files written; `ruff` and `pyright` clean.

### [x] 1.3 sandbox chassis
- **Spec:** [sandbox.md](sandbox.md) §8 (Dockerfile, compose), §9 (package layout), §7.1 (`lesson` layout).
- **Goal:** the sandbox package and the image definition of sandbox.md §8.
- **Tasks:** `pyproject.toml` + `requirements.lock` (hashes, `uv export`), `Dockerfile` exactly as sandbox.md §8 (incl. the `.pth` file for `lesson` and `manim checkhealth`), `src/sandbox/main.py` with a `GET /health` stub, `lesson/__init__.py` placeholder, test folder.
- **Done when:** files written; static checks clean.

### [x] 1.4 llm-shim chassis
- **Spec:** [llm-shim.md](llm-shim.md) §7 (layout, settings, startup checks).
- **Goal:** the shim package of llm-shim.md §7 with its settings and startup checks.
- **Tasks:** `pyproject.toml` + `uv.lock` with a `shim` script, `src/shim/` modules as stubs, `settings.py` (all settings of llm-shim.md §7), `README.md`, tests folder.
- **Done when:** files written; static checks clean.

### [x] 1.5 frontend chassis
- **Spec:** [frontend.md](frontend.md) §4 (folders, import rules), §9 (styling stack, tokens), §11 (tooling, scripts); [architecture.md](architecture.md) §7.
- **Goal:** the Vite app skeleton of frontend.md §4 and §11, and its Caddy image.
- **Tasks:** Vite + React + TS (`npm install`, `package-lock.json`), Tailwind v4 with the token names of frontend.md §9 (placeholder values), eslint (incl. the `no-restricted-paths` import rules of frontend.md §4) + prettier, Vitest + Testing Library + MSW setup, `@/` alias, empty folder tree, scripts `dev` / `build` / `test` / `lint` / `gen:api`, Vite proxy for `/api` and `/media`. `Dockerfile` (Node build → Caddy) and `Caddyfile` (`{$SITE_ADDRESS}`, `reverse_proxy /api/* /media/*` to the backend with `flush_interval -1` for SSE, SPA fallback to `index.html`, security headers).
- **Done when:** files written; `eslint`, `tsc --noEmit`, `prettier` clean.

### [x] 1.6 AGENTS.md files
- **Spec:** the decision tables of each service doc ([backend.md](backend.md) §1, [sandbox.md](sandbox.md) §2, [llm-shim.md](llm-shim.md) §2, [frontend.md](frontend.md) §1) and [architecture.md](architecture.md) §5 (backend layers, data rules), §7 (frontend rules).
- **Goal:** an agent working in one service finds what it needs without loading all docs.
- **Tasks:** one `AGENTS.md` per service, **at most ~50 lines each**: purpose (2–3 lines); which doc sections to read for which task (links, not copies); commands; the hard rules of that service (e.g. backend: layer direction, `user_id` on every learner read, no transaction across an LLM call; sandbox: the container is the security boundary, no state; shim: no business logic, never deployed; frontend: server data only via Query hooks, generated API types, one `MathMarkdown`); "Detailed plan: [service doc], build order §N; overall order: docs/implementation-plan.md step N"; current status. Root `AGENTS.md`: link the four files and this plan.
- **Done when:** each file is ≤ ~50 lines and every rule in it links to the doc section it comes from.

### [x] 1.7 Review gate – Step 1
- Read-through against architecture.md §2, §8, §9 and sandbox.md §8: every container, network, port, volume and hardening setting is in the files.
- Static checks clean in all four folders; AGENTS.md sizes checked.
- **Added to the joint test list:** the stack builds and starts from `README.md`; sandbox has no internet and can't reach `web`; the backend reaches the host at `host.docker.internal:8001` (architecture.md §12); `python -I -c "import lesson"` works in the sandbox.

---

## Step 2 – llm-shim

**Goal:** the shim's code is complete: the `openai` SDK can call it exactly like OpenAI (plain and structured output, OpenAI-shaped errors), and the subscription is protected.

**Detailed plan:** [llm-shim.md](llm-shim.md), whole doc; its build order is §9, which the substeps below follow. Context: [architecture.md](architecture.md) §3, D6.

### [x] 2.1 CLI runner and output parsing
- **Spec:** [llm-shim.md](llm-shim.md) §2 (S1–S4, S7, S9), §4, §8 (pinned fields, contract test).
- **Goal:** one CLI call is started safely and its JSON output is parsed into a typed `CliResult`.
- **Tasks:** `cli.py` (flags of llm-shim.md §4, temp cwd, stdin, env without `ANTHROPIC_API_KEY`, process group, timeout, tree kill, native-executable check), `cli_output.py`, `fake_claude.py`, `test_cli.py`, `test_contract.py` (`-m contract`; **written, not run**: it calls the real CLI).
- **Done when:** written; static checks clean.

### [x] 2.2 API happy path
- **Spec:** [llm-shim.md](llm-shim.md) §3 (request fields, prompt mapping, response mapping), S5, S6.
- **Goal:** `POST /v1/chat/completions` (plain + `json_schema`), `GET /v1/models`, `GET /health` as in llm-shim.md §3.
- **Tasks:** `schemas.py`, `transcript.py` (single message and history transcript with escaping), endpoints, concurrency semaphore with queue timeout; `test_transcript.py`, `test_api.py`.
- **Done when:** written; static checks clean.

### [x] 2.3 Error mapping
- **Spec:** [llm-shim.md](llm-shim.md) §5, S8; [architecture.md](architecture.md) §5 (LLM status table).
- **Goal:** every row of llm-shim.md §5 maps to the documented status and body.
- **Tasks:** `errors.py`; one `fake_claude` test per row in `test_errors.py`.
- **Done when:** written; static checks clean.

### [x] 2.4 Protection and startup checks
- **Spec:** [llm-shim.md](llm-shim.md) §6, §7 (startup checks).
- **Goal:** only the backend can spend the subscription.
- **Tasks:** middleware (bearer key, `Origin`, `Host`), startup checks; their tests.
- **Done when:** written; static checks clean.

### [x] 2.5 SDK compatibility test
- **Spec:** [llm-shim.md](llm-shim.md) §8 (SDK compatibility row).
- **Goal:** a test that drives the shim with the real `openai.AsyncOpenAI` (in-process ASGI + fake CLI) for both output modes and every error class.
- **Done when:** written; static checks clean.

### [x] 2.6 Review gate – Step 2
- Read-through: every row of llm-shim.md §3, §5, §6 and §8 has code and a test.
- **Added to the joint test list:** the shim test suite; the contract test against the real CLI (with the user logged in); one structured call from inside the backend container through `host.docker.internal:8001`.

---

## Step 3 – sandbox

**Goal:** the sandbox's code is complete: numerical solutions, formula checks, scene renders with per-step checks and burned-in subtitles, and video assembly, all isolated and returning structured results.

**Detailed plan:** [sandbox.md](sandbox.md), whole doc; its build order is §11, which the substeps below follow. The `lesson` contract and the error vocabulary come from [video-pipeline.md](video-pipeline.md) ("Helper library contract", V4); `solution_code` from [test-pipeline.md](test-pipeline.md) §8.2. Manim help: `.claude/skills/manim/` (Manim CE 0.22).

### [x] 3.1 Process runner and isolation (the boundary first)
- **Spec:** [sandbox.md](sandbox.md) §2 (X1, X2, X8), §8 (container, residual risks), §9 (`procs` and isolation test rows); [architecture.md](architecture.md) §4.
- **Goal:** child processes with limits, timeouts, disconnect handling and output caps; the isolation tests.
- **Tasks:** `procs.py`, queues per kind (X8), `/health` with queue lengths; `procs` tests and the in-container isolation tests.
- **Done when:** written; static checks clean.

### [x] 3.2 `/python/run`
- **Spec:** [sandbox.md](sandbox.md) §3 (`/python/run`), §4; [test-pipeline.md](test-pipeline.md) §8.2.
- **Goal:** `solution_code` returns a scalar or a typed error.
- **Tasks:** `static_checks.py` (Python part), `python_runner.py` + child runner; a test per `error.kind`, coercion cases, "printed fake result is ignored".
- **Done when:** written; static checks clean.

### [x] 3.3 `lesson` core
- **Spec:** [sandbox.md](sandbox.md) §7.1–§7.3; [video-pipeline.md](video-pipeline.md) "Helper library contract" and V2 (zones, colors, object kinds).
- **Goal:** the helper contract: `LessonScene` with `reg/get/unreg/replace/step`, the state/timing/layout checks, zones and `place`, subtitles and subcaptions.
- **Tasks:** `theme.py`, `layout.py`, `storyboard.py`, `scene.py`, `checks.py`, `subtitles.py`; unit tests of the checks without rendering; 2 hand-written golden scenes.
- **Done when:** written; static checks clean.

### [x] 3.4 Render and LaTeX endpoints
- **Spec:** [sandbox.md](sandbox.md) §2 (X3–X7), §3 (`/manim/*`), §5, §6; [video-pipeline.md](video-pipeline.md) V4 (error report examples).
- **Goal:** `/manim/render-scene` and `/manim/render-latex` with error reports in the V4 vocabulary.
- **Tasks:** `static_checks.py` (scene part), `manim_runner.py` (CLI call, `report.json`, traceback trimming), `latex.py` (TeX restrictions), `media.py` (artifact verification). Step-end frames for V5 are **not** built (V5 is not in v1); `step_end_times` are returned. Failure fixtures per error kind.
- **Done when:** written; static checks clean.

### [x] 3.5 Components and `/lesson/api`
- **Spec:** [sandbox.md](sandbox.md) §7.4, §7.5, §3 (`/lesson/api`); [video-pipeline.md](video-pipeline.md) "Prompts → Storage" (`lesson_version`).
- **Goal:** the components needed by the six spec topics (dot product, gradient, eigenvectors, SVD, softmax, KL divergence), documented for `{{helper_api}}`.
- **Tasks:** `components/`, `api_doc.py`, `/lesson/api`; a zone test per component; one golden scene per spec topic.
- **Done when:** written; static checks clean.

### [x] 3.6 `/video/assemble`
- **Spec:** [sandbox.md](sandbox.md) §3 (`/video/assemble`), §9 ("Assembly detail").
- **Goal:** scenes joined without re-encoding, subtitles shifted by measured durations.
- **Tasks:** `assemble.py`, endpoint, a test joining 3 golden scenes.
- **Done when:** written; static checks clean.

### [x] 3.7 Review gate – Step 3
- Read-through: every endpoint, error kind and limit of sandbox.md §3–§8 is implemented; the `lesson` API matches the V3 prompt of video-pipeline.md.
- `{{helper_api}}` text read by the user: is it enough for an LLM to write a scene?
- **Added to the joint test list:** the sandbox test suite in the real container; isolation tests with the compose limits; golden renders looked at by a human; draft/final render times on 2-vCPU limits (confirm the render concurrency default).
- *Done 2026-12-05:* read-through against sandbox.md §3–§8 and the helper contract; the decisions taken while implementing are in sandbox.md §13 (and video-pipeline.md's contract now says the subtitle shows *during* its step). Static checks clean. The `{{helper_api}}` text was generated (import only) for the user to read.

---

## Step 4 – backend

**Goal:** the backend's code is complete: the whole public API of architecture.md §6 for several isolated learners (accounts, keys, LLM status, topics with explanation and prerequisites, tests, Q&A, video), with jobs, SSE and resume-on-retry. Tests use `FakeLLM` / `FakeSandbox` (no real model, ever).

**Detailed plan:** [backend.md](backend.md) (database, classes, services, testing) on top of [architecture.md](architecture.md) §5–§6 (layers, LLM provider, model selection, jobs, data rules, public API). Each feature's pipeline and prompts are in its pipeline doc: [explanation-pipeline.md](explanation-pipeline.md), [test-pipeline.md](test-pipeline.md), [video-pipeline.md](video-pipeline.md). Behaviour comes from [user_stories.md](user_stories.md).

### [x] 4.1 Foundation
- **Spec:** [backend.md](backend.md) §1 (B1–B13), §2, §3, §4, §6.1, §6.3, §6.7, §7; [architecture.md](architecture.md) §5 (layers, data rules).
- **Goal:** database, domain and wiring without features.
- **Tasks:** `db/database.py` (pragmas, `BEGIN IMMEDIATE`), the first Alembic migration with **all** tables, indexes, `CHECK`s and views, `domain/` (enums, transitions, errors, `match_key`, test mix, numeric parsing), `UnitOfWork` (events after commit), repositories (every learner read takes `user_id`), `EventBus`, error handler, `AppContainer`, lifespan; database and domain tests.
- **Done when:** written; static checks clean.

### [x] 4.2 Accounts
- **Spec:** [backend.md](backend.md) §3.0, §6.6 (`AuthService`, `AccountService`, register flow, `Maintenance`), §6.7 (authentication dependency), §8 (accounts, isolation rows); [architecture.md](architecture.md) D4, §6 (auth/account endpoints), §9 (admin commands, backups); [user_stories.md](user_stories.md) Epic 1.
- **Goal:** invite-only accounts with sessions (US-01, 40, 41, 45).
- **Tasks:** `AuthService`, `cli.py`, throttling, `current_user` router dependency, account deletion, `Maintenance`; account tests; the **two-user isolation test** generated from the OpenAPI route list, so every later endpoint is covered automatically.
- **Done when:** written; static checks clean.

### [x] 4.3 LLM access
- **Spec:** [architecture.md](architecture.md) D2, D3, D5, D7, §1 (risk), §5 (LLM provider, model catalog and selection, API keys, LLM status); [backend.md](backend.md) §3.0 (`user_api_keys`, `user_settings`), §3.8, §6.2, §8 (provider, LLM status, secrets rows); [user_stories.md](user_stories.md) US-39, US-43, US-44, US-46.
- **Goal:** keys, model choice, the provider with one retry rule, the call log and the live LLM status (incl. automatic re-check and *Check again*).
- **Tasks:** `ModelCatalog`, `KeyVault`, `OpenAICompatProvider`, `StepLLM`, `LLMFactory`, `LLMStatusTracker`, `ModelService`, key/settings/models/status endpoints, SSE endpoint, startup check of every schema against the strict subset; provider tests against a fake HTTP server, status tests, secrets test.
- **Done when:** written; static checks clean.

### [x] 4.4 Jobs, prompts, sandbox client
- **Spec:** [backend.md](backend.md) §3.7, §6.4, §6.5 ("Prompts" bullet); [architecture.md](architecture.md) §5 (Jobs); [sandbox.md](sandbox.md) §10; prompt conventions in [explanation-pipeline.md](explanation-pipeline.md) §9 and [test-pipeline.md](test-pipeline.md) §8.1.
- **Goal:** the shared machinery of every pipeline.
- **Tasks:** `JobRunner`, `JobContext`, startup recovery, `PromptLibrary` + `manifest.toml` hash test, `HttpSandboxClient`, `FakeSandbox`, `FakeLLM`; tests for resume, cancel-and-await, recovery.
- **Done when:** written; static checks clean.

### [x] 4.5 Topics, explanation, prerequisites
- **Spec:** [explanation-pipeline.md](explanation-pipeline.md), whole doc (stages 0–3, titles and matching, prompts §9); [backend.md](backend.md) §3.1, §3.2, §4 (`v_topic_summary`, `v_prerequisite`, `v_topic_lineage`, `v_topic_incoming_link`), §6.6 (create, explanation finished, unlock, delete flows); [architecture.md](architecture.md) §6 (topic and prerequisite endpoints, `TopicDetail`); [user_stories.md](user_stories.md) Epics 2–4, US-06.
- **Goal:** US-02–US-18, US-38, US-42 through the API.
- **Tasks:** prompt templates of explanation-pipeline.md §9, `TopicValidator`, `ExplanationPipeline` (write, checks incl. KaTeX via `quickjs`, `ConceptExtractor`), `TopicService`, `SuggestionService`, topic endpoints, `TopicDetail`; pipeline and service tests.
- **Done when:** written; static checks clean.

### [x] 4.6 Tests
- **Spec:** [test-pipeline.md](test-pipeline.md), whole doc (steps, evaluation, prompts P1–P5, T1); [backend.md](backend.md) §3.4, §4 (`v_test_summary`, `v_test_question_public`), §6.5 (`QuestionTypeHandler`), §6.6 (opening a test, closing the page, `ExamWatcher`), §6.7 (response schema families); [user_stories.md](user_stories.md) Epic 6.
- **Goal:** US-25–US-31, backend side.
- **Tasks:** prompt templates P1–P5, T1; generation and evaluation pipelines, `TestService` (`open` → `in_progress`, answers, heartbeat, leave, evaluate, retries, explain message), `ExamWatcher`; "tests closing" and **answer secrecy** tests.
- **Done when:** written; static checks clean.

### [x] 4.7 Q&A
- **Spec:** [backend.md](backend.md) §3.5, §4 (`v_chat_skipped_concept`), §6.5 (`ConceptExtractor`), §6.6 (chat question, retry flows); [architecture.md](architecture.md) §5 (Conversations); [explanation-pipeline.md](explanation-pipeline.md) §9.4 (extractor, Q&A variant); [test-pipeline.md](test-pipeline.md) §6, §8.7; [user_stories.md](user_stories.md) Epic 7, US-31.
- **Goal:** US-32–US-37 and the Explain flow.
- **Tasks:** chat prompts, `ChatAnswerPipeline`, held answers, `continue_`, `retry`, `explain_question`, `close`; service tests.
- **Done when:** written; static checks clean.

### [x] 4.8 Video
- **Spec:** [video-pipeline.md](video-pipeline.md), whole doc (algorithm steps 1–6, prompts V1–V4; V5 not in v1); [backend.md](backend.md) §3.3, §3.6, §6.5 (video bullet, `SceneStore`), §6.6 (unlock → `start_queued`); [sandbox.md](sandbox.md) §3, §10; [user_stories.md](user_stories.md) US-11, Epic 5.
- **Goal:** US-11, US-19–US-24: a ~2-minute video with subtitles.
- **Tasks:** prompt templates V1–V4 + the condensed `{{manim_guide}}`, V1/V2 with checks and `StateTracker`, V3/V4 with code checks, render-and-fix loop with one code regeneration per scene, `SceneStore`, final render, assembly, `MediaStore`, `VideoService` (one active video per learner, queued start at unlock, cancel, retry of failed scenes only), media endpoint with Range; pipeline tests (fix loop, regeneration, resume) and the video-limit concurrency test.
- **Done when:** written; static checks clean; `openapi.json` exported for step 5.

### [x] 4.9 Review gate – Step 4
- Read-through: every table, view and service method of backend.md exists; the exported OpenAPI schema matches architecture.md §6 (paths, status codes, `409`/`422` bodies); every backend.md §8 test level has tests.
- **Added to the joint test list:** the backend test suite; a manual run against the shim (dev learner with the `claude-shim` key) for explanation, test, Q&A and one video per spec topic; the evaluation sets of explanation-pipeline.md §10 and video-pipeline.md; later, with OpenAI keys (costs money): the strict-schema contract test and the catalog defaults (architecture.md §12).

---

## Step 5 – frontend

**Goal:** the frontend's code is complete: every Must and Should user story has its UI, against the API types generated from the backend's exported schema.

**Detailed plan:** [frontend.md](frontend.md), whole doc; its build order is §13, which the substeps below follow. Rules: [architecture.md](architecture.md) §7; API: §6; behaviour: [user_stories.md](user_stories.md) (Layout and the epics).

### [x] 5.1 Base
- **Spec:** [frontend.md](frontend.md) §2 (routes, route tree), §5 (query keys), §6.1, §6.2, §10 (errors, loading, auth).
- **Goal:** primitives, typed API client, router with guards.
- **Tasks:** `gen:api` from the exported `openapi.json`, `components/ui/` primitives, `api/client.ts` + errors + 401 handling, `router.tsx` with `RequireAuth` / `PublicOnly`, `paths.ts`, `queryKeys.ts`, MSW handlers typed from the schema; primitive and guard tests.
- **Done when:** written; static checks clean.

### [x] 5.2 Auth, settings, LLM status, live updates
- **Spec:** [frontend.md](frontend.md) §5.1 (`auth`, `account`, `llm` rows), §5.2 (`useLlmGate`), §6.3 (`llm/`, `auth/`, `account/`), §8; [architecture.md](architecture.md) §5 (LLM status), §6 (SSE events); [user_stories.md](user_stories.md) Epic 1.
- **Goal:** US-01, 39–41, 43–46.
- **Tasks:** login/register pages, settings page, `LlmStatusIndicator` with *Check again*, `useLlmGate` / `LlmGatedButton`, `lib/events.ts`; tests of the event mapping and `LlmGatedButton`.
- **Done when:** written; static checks clean.

### [x] 5.3 Topics
- **Spec:** [frontend.md](frontend.md) §3 (layout), §6.2 (`MathMarkdown`, `AsyncState`), §6.3 (`topics/`), §7; [user_stories.md](user_stories.md) Epics 1–2, 4.
- **Goal:** US-02–US-12, 18, 38.
- **Tasks:** `AppShell`, sidebar, new-topic page, topic page with `AsyncState`, `MathMarkdown`; `MathMarkdown` XSS tests.
- **Done when:** written; static checks clean.

### [x] 5.4 Prerequisites and breadcrumb
- **Spec:** [frontend.md](frontend.md) F3, §5.2 (`useTrail`, `useOpenPrerequisite`), §6.3 (`prerequisites/`); [backend.md](backend.md) §4 (`v_prerequisite` states); [user_stories.md](user_stories.md) Epic 3.
- **Goal:** US-13–US-17, US-42.
- **Tasks:** components and hooks of the Spec; `PrerequisiteItem` tests for the four states.
- **Done when:** written; static checks clean.

### [x] 5.5 Q&A
- **Spec:** [frontend.md](frontend.md) F4, §5.2 (`useChatVisible`), §6.3 (`chat/`); [user_stories.md](user_stories.md) Epic 7.
- **Goal:** US-32–US-37.
- **Done when:** written; static checks clean.

### [x] 5.6 Tests
- **Spec:** [frontend.md](frontend.md) F1, F2, §3 (pinned practice test), §5.2 (`useAnswerDraft`, `useTestPresence`, `useExamBlocker`), §6.3 (`tests/`), §10 (exam reopened), §11; [backend.md](backend.md) §6.6 (opening a test, closing the page); [user_stories.md](user_stories.md) Epic 6.
- **Goal:** US-25–US-31.
- **Tasks:** menu, config, `TestRunner`, practice panel, exam route with blocker and `beforeunload`, `useAnswerDraft`, `useTestPresence`, result page, *Explain*; the frontend.md §11 tests for answers, presence and exam.
- **Done when:** written; static checks clean.

### [x] 5.7 Video
- **Spec:** [frontend.md](frontend.md) §5.2 (`useVideoReadyToast`), §6.3 (`video/`); [backend.md](backend.md) §4 (`video_busy`, `video_active`); [user_stories.md](user_stories.md) US-11, Epic 5.
- **Goal:** US-11, US-19–US-24.
- **Tasks:** video menu (one active video per learner, tooltip names the topic), config dialog, player with download, "video ready" toast.
- **Done when:** written; static checks clean.

### [x] 5.8 Polish
- **Spec:** [frontend.md](frontend.md) F9, §6.1 (`Sheet`), §9 (accessibility rules), §11.
- **Goal:** sheets below 1024 px, accessibility rules, the remaining frontend.md §11 tests.
- **Done when:** written; static checks clean.

### [x] 5.9 Review gate – Step 5
- Read-through: every component and hook of frontend.md §5–§8 exists; every Must and Should user story has its UI (checklist US-xx → component).
- **Added to the joint test list:** the frontend test suite; the user-story walkthrough in the browser.
- **Done 2026-12-07** (read-through, nothing run). Every hook and component named in frontend.md §5–§8 exists; three had other names in the code, and the doc now says what the code does: the topic search is inline in `TopicSidebar`, the "video ready" toast is the `onVideoReady` effect of `app/EventStream.tsx`, the toast primitive is `Toaster` + `toast()`. Static checks clean (`tsc --noEmit`, eslint, prettier). The tests never reach a server: MSW mocks the network (`onUnhandledFrame: "error"` fails a test on any request without a handler), and the jsdom origin is now pinned to the handlers' `http://localhost:3000` (`vite.config.ts`). The Caddy CSP allows inline styles, which KaTeX's output needs.
- **Checklist, user story → UI** (all Must and Should stories have their UI; US-33 is Could and is built too):

  | Stories | Where |
  |---|---|
  | US-01, 40, 41 | `LoginForm`, `RegisterForm` + `InvalidInviteNotice`, `TopBar` *Log out*; `PublicOnly` / `RequireAuth` |
  | US-43, 44, 45, 46 | `SettingsPage`: `ApiKeyCard` (spending-limit advice), `DeleteAccountCard`, `HelperModelsCard` |
  | US-39 | `LlmStatusIndicator` (*Check again*), `LlmGatedButton` / `useLlmGate` on every LLM action |
  | US-02, 03, 04, 05, 06 | `TopicSidebar` (newest first from the backend, busy spinner, search), `TopicActionsMenu` → `RenameTopicDialog`, `DeleteTopicDialog` (names the linking topics) |
  | US-07–12, 38 | `NewTopicPage` + `NewTopicForm` (`SuggestionChips`, `ClarificationBox`, *Add a video*), `TopicPage` + `ExplanationSection` (`AsyncState`, *Retry*) |
  | US-13–17, 42 | `PrerequisiteList` / `PrerequisiteItem` (four states), `UnlockButton`, `useOpenPrerequisite`, `Breadcrumb` (`lib/trail.ts`) |
  | US-18 | `MathMarkdown` in `ExplanationSection` |
  | US-19–24 | `VideoMenu`, `VideoConfigDialog`, `VideoPlayerDialog` (download), the "video ready" toast |
  | US-25–31 | `TestMenu`, `TestConfigDialog`, `TestRunner`, `PracticeTestPanel`, `ExamPage` / `ExamView` (blocker, `beforeunload`), `TestResultPage` / `ResultView` (*Explain*) |
  | US-32–37 | `AskButton`, `ChatPanel` (`MessageList`, `ConceptCheck`, `ChatComposer`, suggested prompts), close with confirmation |

- **Left for the browser walkthrough** (can't be judged by reading): the layout at real widths (three columns ≥ 1024 px, sheets below); KaTeX output next to the backend's formula check (`remark-math` must find the same formulas); the exam's `beforeunload` question and the beacon on a real tab close; the video player's seeking (Range) and the downloads.

---

## Joint local testing (after step 5, together with the user)

Not part of the five steps and not done alone. Everything runs **locally**; nothing is deployed.

1. Build and start the dev stack (`README.md`); work through the joint test list collected at each review gate, in step order: chassis → shim → sandbox → backend → frontend.
2. The user logs in to the Claude CLI; the shim contract test and the manual LLM runs use it.
3. Walk through every Must and Should user story in the browser; failures become tasks, fixed and re-tested.
4. A local production-mode run (`APP_ENV=production`, the built `web` image).

### Joint test list (filled at each review gate)

**Step 1 – chassis** (run 2026-12-05, Docker Desktop on Windows; results below)
- [x] `docker compose -f compose.yaml -f compose.dev.yaml up --build` builds all three images and starts them; all healthy. *Found:* the Manim image ships Python 3.14, the sandbox was locked for 3.12, so pip tried to compile `pydantic-core` (no compiler) → sandbox re-locked for 3.14 (sandbox.md §8). `manim checkhealth` exits 0 even on failure and ends with a prompt that aborts the build → the Dockerfile now checks its output.
- [x] The production stack builds and starts (`compose.yaml` alone, `SITE_ADDRESS=localhost`): HTTPS 200, HTTP → 308 to HTTPS, only `web` publishes ports. The backend refuses to start (exit 3) without the key, with `ENABLE_DEV_SHIM=true` and with `LLM_LOG_PAYLOADS=true`. *Found:* the refusal was a pydantic validator, whose error prints the raw settings, including the encryption key (B13) → now a plain check in the lifespan; the message names problems only (test added).
- [x] Sandbox isolation: no internet, no DNS, `web` unreachable; root filesystem read-only, `/tmp` writable; `manimuser`, no capabilities, `NoNewPrivs`; no secrets in the environment. Note: the backend (`backend:8000`) is reachable from the sandbox, as designed (shared `sandbox_net`).
- [x] From inside the backend container, `host.docker.internal:8001` reaches the shim on the host (Windows, shim bound to `127.0.0.1`). The request arrives with client address `127.0.0.1`, so only the `Host` header tells it apart from a local caller.
- [x] `python -I -c "import lesson"` works in the sandbox (Python 3.14.10, `/opt/lessonlib/lesson`).
- [x] `requirements.lock` vs the Manim image: `pip check` reports no broken requirements; `checkhealth` healthy.
- [x] `GET /api/health` 200 through `web` (`127.0.0.1:8080`) and directly (`127.0.0.1:8000`); security headers and CSP present; the page has no inline script, its assets load; SPA fallback works. Not checked in a real browser (React mount under the CSP): do it in step 5.
- [x] Test suites green: backend 9, sandbox 1, shim 4, frontend 1. (The first frontend run timed out on a cold start; reruns pass in ~6 s.)
- Note: `npm audit` reports 2 moderate findings in `postcss-selector-parser` (through `@tailwindcss/typography`, build time only); re-check before release.
- Note: no HSTS header (the docs don't ask for one); decide before release.

**Step 2 – llm-shim** (run 2026-12-05, Windows, Claude CLI 2.1.337; all passed, no code changes needed)
- [x] `cd llm-shim && uv run pytest`: 116 passed in ~24 s (fake CLI), including the process-tree kill on timeout, cancel and disconnect.
- [x] Static checks clean (ruff, format, pyright).
- [x] `uv run pytest -m contract`: passed with one real `haiku` call; the pinned fields (incl. `api_error_status` on success) are as documented.
- [x] `uv run shim` starts and logs `Claude CLI 2.1.337 at C:\Users\Dell\.local\bin\claude.EXE`; refuses a `.cmd` CLI, a missing CLI path and a short key with a clear message. `/health` works with the key; no key → `401`, an `Origin` header → `403`.
- [x] From the backend container through `host.docker.internal:8001` with the real `openai` SDK (`max_retries=0`): `models.list`, a plain call (3.8 s, model `claude-haiku-5-5`, usage filled), a structured call (2.3 s, valid JSON), a 3-turn history (correct answer), an unknown model → `NotFoundError model_not_found`.
- [x] `/health` showed `in_flight: 1` during a call; the client giving up after 6 s left no CLI process (logged as `499 client_disconnected`). The log holds no prompt or answer text.
- [ ] Still open, when they first happen for real: the usage-limit and logged-out answers. Save their JSON as fixtures and adjust `errors.USAGE_LIMIT_PATTERN` / `LOGIN_PATTERN` (stand-ins now).

**Step 3 – sandbox** (run 2026-12-05, Docker Desktop on Windows; all items pass after the fixes below; the human look at the renders is the user's)
- [x] `cd sandbox && uv run pytest` on the host: 120 passed, 75 skipped (`linux`/`render`/`container`). *Found:* a test expected the wrong part of a dunder error (`().__class__.__subclasses__()` reports the outer `__subclasses__` first) → test fixed.
- [x] `docker compose -f compose.yaml -f compose.test.yaml run --rm sandbox-test`: **195 passed** (procs, `/python/run`, LaTeX, the six golden scenes at draft and final, every failure fixture, assembly of 3 scenes, isolation). *Found:*
  - The image installed the service's dependencies with plain `pip`, which is the **system** Python's; Manim lives in the venv `/opt/venv`, so the service ran outside it (step 1's stub hid this) → `python -m pip` and `python -m uvicorn` (Dockerfile, sandbox.md §8).
  - `Text` built in the test process caches SVGs under `./media`, and the test stage's working directory is read-only → the tests point Manim's `media_dir` at a temp dir (`conftest.py`). The service is not affected (its children run in their run dirs).
  - Four golden scenes failed "registered but not on screen": animating a part of a registered group (`bars.set_values()`, `eq.reveal()`) makes Manim's `Scene.add` split the group into its parts → "on screen" now means the mobject or all its leaf parts (sandbox.md §7.3, §13; tests added).
  - LaTeX errors lost the name of the undefined sequence, and `l.N` inside `align*` always points at its end → the name comes from the error's top context line, the line from the formula line using it; other errors carry no line (sandbox.md §5, §13; the unit test now uses a real log).
  - `\write18` compiles (TeX only logs it); the test wrongly required a failure → it now checks that the command didn't run. `\input{/etc/passwd}` fails as designed ("Not reading from /etc/passwd (openin_any = p)").
  - `\frac{1}{2` is `ok`: Manim's `MathTex` closes unbalanced braces itself, so it renders in a scene too → test changed to `x^2^3` ("Double superscript").
- [x] Memory limits (peak virtual memory, which `RLIMIT_AS` limits): final renders 1.12–1.14 GB and drafts 0.94–1.01 GB of 2 GB; LaTeX passes under 2 GB; `/python/run` with NumPy + SymPy (integral + 300×300 SVD) 184 MB of 512 MB. Without `OPENBLAS_NUM_THREADS=1` (already in `procs.base_env`) the same run takes 465 MB, because OpenBLAS reserves memory per host core: keep that variable.
- [x] Render times with the compose limits (1.5 CPUs, one at a time), for 11–13 s scenes: draft 5.8–7.6 s, final 12.1–14.5 s (about 1.1 s per second of video at final). A 30 s scene stays far under the 120 s / 300 s timeouts; `RENDER_CONCURRENCY=1` confirmed for 1.5 CPUs.
- [x] In the stack (`docker compose up sandbox`): `/health` lists the 4 queues with `manim_version` 0.22.1; `/lesson/api` returns the API text (9.3k characters, `lesson_version` `0.1.0+1b5b2c94`). During a final render (16 s through the service) `/health` answered (`render: running 1`) and the container stayed `healthy`.
- [x] Disconnect: the client gave up after 4 s of a ~16 s render; the `manim render` child seen at 3 s was gone right after, and `/tmp` was empty (run dir removed).
- [x] **For the user** (signed off 2026-12-06 without a separate look; real videos seen instead): look at the golden renders in `sandbox/test-output/` (`*-draft.mp4`, `*-final.mp4`, `.srt`; frame grids in `frames/`). A first look at the frames: subtitles readable on their backdrop and matching the picture, Inter font, nothing clipped, transformed grids stop at the subtitle backdrop. To judge: formulas (`MathTex`, size medium = 36) look smaller than `Text` of the same size; if that is unwanted, raise the formula sizes in `lesson/theme.py`.
- Note: `starlette.testclient` warns that `httpx` is deprecated in favour of `httpx2` (test-only; the shim already uses `httpx2`). Harmless now; switch when a dependency update is due.

**Step 4 – backend** (items 1–7 run 2026-12-06, Docker Desktop on Windows: all pass after the fixes below. Item 8 needs OpenAI keys)
- [x] `cd backend && uv run pytest`: **187 passed** (fakes only), no warnings; ruff, format and pyright clean. The same suite on **Linux** (`uv:python3.12-bookworm-slim`, same lockfile, copy of the source): 187 passed, ruff and format clean. *Found:*
  - **Four JSON columns were `NOT NULL`** although they are filled later (`plan_json`, `start_state_json`, `storyboard_json`, `judge_points`): every video request would have failed at insert → nullable in the model and the migration `0001` (backend.md §3).
  - **The strict-schema builder dropped fields named `title`** (it dropped the keyword at every level, including inside `properties`): the backend could not start (`check_all`), and the topic, concept and video-plan schemas lost their titles → `_fix` skips the name level of `properties`/`$defs`; regression test in `test_schemas.py`.
  - **Backups never worked:** `VACUUM INTO` ran inside the `BEGIN IMMEDIATE` the connection hook starts → the hook skips connections in `AUTOCOMMIT` (`db/database.py`).
  - **The invite code appeared in uvicorn's access log** (`GET /api/auth/invites/<code>`, B13) → `app/logs.py` redacts it to `***`; test in `test_secrets.py`.
  - `respx` doesn't patch `httpx2`, the HTTP client of the `openai` SDK 3.x → the provider tests use an `httpx2.MockTransport` given to the provider; `respx` removed (backend.md §8).
  - Test-only: the resume test compared with the uncleaned lesson; pytest tried to collect the `TestMode`/`TestStatus` enums (`__test__ = False`).
- [x] Dev stack (`docker compose -f compose.yaml -f compose.dev.yaml up --build -d`): the backend is `healthy`; the lifespan migrated `/data/app.db` to `0001` (all tables and views, WAL), created `/media/videos`, and `Maintenance` wrote `/data/backups/app-….db` 60 s after start (`integrity_check` ok). `GET /api/health` → `{"status":"ok","sandbox":true}` on `127.0.0.1:8000` and through Caddy on `:8080`. A restart shuts down and starts again cleanly. Static checks in the image: not possible and not needed, because the image is built `--no-dev` on purpose; they are covered by the Linux run above.
- [x] Admin CLI (`docker compose exec backend python -m app.cli …`): `create-invite` prints `https://<SITE_ADDRESS>/register?invite=…`, `--days 0` refused; `list-invites` shows id, expiry and note; `revoke-invite` (the revoked code then answers `not_found`; unknown id → "No such invite."); registration with the link → `201`, the invite is used up; `reset-password` (a mismatch or a short password is refused; afterwards the old session and the old password → `401`, the new one works); `delete-user` (a wrong confirmation keeps the user; case-insensitive name; afterwards no user, session or settings rows and the session → `401`). The video folder removal is covered by `test_accounts.py` (no video existed in the stack yet). Without a TTY (`exec -T`) `getpass` warns that the input may be echoed; an interactive `exec` doesn't.
- [x] KaTeX in `quickjs` (backend.md §10), run 2026-12-06 with three real explanations from the shim (dev learner, `claude-shim` key; SVD *from the beginning*, KL divergence and gradient *refresh*, model `sonnet`): validation (`haiku`, structured) 3–4 s per topic, the whole job 28–40 s (one write, one extract, no rewrite), 4–7 prerequisites each. All **279 formulas** (23 display, incl. `aligned`) pass; the check takes **61–161 ms per lesson**, loading KaTeX into QuickJS 0.05 s. Broken formulas are reported with KaTeX's message: unknown macro, missing brace, unclosed `aligned`, double superscript; an unclosed `$` gets the parser's own message. The options match the frontend's (version 0.19.1, `trust: false`; `strict` only warns in both; `throwOnError` differs on purpose). Not testable before step 5: that `remark-math` finds the same formulas as the backend's delimiter parser (check in the browser walkthrough).
  - *Found:* KaTeX marks the error position with combining underlines (`\̲n̲r̲o̲m̲`), which went into the rewrite prompt and made the LaTeX unreadable → stripped (backend.md §11); the KaTeX check got its own test with the real KaTeX (`tests/test_katex.py`; there was none).
  - Note (test script, not the app): polling every 5 s hit uvicorn's 5 s keep-alive timeout once ("server disconnected"); a client polling at that interval must retry. The frontend uses SSE, not polling.
- [x] Manual run against the shim (dev learner, `claude-shim` key saved through *Settings*): register via invite, key check, model list, LLM status and *Check again*; a vague topic (clarification), a valid topic (explanation, prerequisites, unlock, open/known), *Retry* after a failure; a practice test and an exam with all three question types (sandbox numericals, MC solver, judge), closing the page during both, *Explain* into the Q&A; Q&A with a concept check, *Continue*, *Retry*, closing the chat; one video per spec topic (dot product, gradient, eigenvectors, SVD, softmax, KL divergence) including a scene fix, *Cancel* and *Retry* of failed scenes only; the one-video-per-learner rule; SSE events arrive and only for the own learner; account deletion.
  - Run 2026-12-06 through the API (scripts, no browser yet), **one video** instead of one per spec topic (the user's choice). **Passed:**
    - Accounts and status: register via invite, key check, model list, `connected`; *Check again* finds a stopped shim (`provider_unreachable`); account deletion (wrong password → `422`, then session and login → `401`).
    - Topics: a vague topic and a non-math topic → `422 needs_clarification` with a question and sensible suggestions, nothing stored; validation 3–7 s; mark a prerequisite known (one-way, as US-15 says); *open* a prerequisite → prefill → the new topic, the prerequisite becomes `linked`; a lesson from a Q&A concept sets `started_topic_id`; another learner's topic → `404`.
    - Tests: a practice test (MC, numerical, theory; 25–45 s to generate, no leaked key fields), answers saved, a `text/plain` beacon on `leave`, reopening keeps all answers; planted answers graded exactly (3/5, after the fix below); an exam evaluated at once on `leave` (4/5; an unanswered question is wrong without a judge call; reopening → `409`); an exam whose browser "crashed" (no `leave`, heartbeats stop) evaluated by `ExamWatcher` 63 s later; *Explain* on a wrong MC answer gives a correct, lesson-based explanation.
    - Q&A: a question → held answer + concept check (4 concepts), asking again while it waits → `409`, *Continue* shows the answer; closing the chat empties it.
    - Video (Gradient, `sonnet`): one-video rule (`409` with the topic's name); 7 scenes, **130 s**, one automatic fix round (scene 0: text overlap), subtitles (34 cues) in sync; Range → `206`, no session → `401`. Resume: after the restart below, *Retry* kept the plan and the 3 finished storyboards and finished in 427 s.
    - SSE: the learner got every event kind (topic, test, chat, video, `llm.status`; ids only); the second learner got none.
  - **Found and fixed** (suite: 197 passed):
    - **A restart left running jobs stuck forever:** `cancel_all` at shutdown marked them `cancelled`, so startup recovery (which looks for `running`/`queued`) never saw them; the video stayed `generating` and blocked every new video. Now shutdown leaves the rows for recovery ("interrupted", backend.md §7 step 7); test `test_shutdown_leaves_running_jobs_for_recovery`. Checked live: restart → `failed` "interrupted by a server restart" → *Retry* resumes.
    - **Every theoretical answer failed to grade** (`evaluation_failed`): the judge saw the rubric numbered "1. 2." but was checked for 0-based indexes, and answered 1..N. Now it returns `rubric_number` (1-based, with a schema description and one prompt line), stored 0-based as before; `test-2` prompt version; test-pipeline.md P5 fixed; two tests (there was no judge test).
    - **The status stayed `connected` when a model check failed** (video request `503`): `ModelService` didn't report the model list to the status → it does (check source); test added.
    - **The subtitles URL was refused** (`422`): `subtitles_url` used the file name `video.srt`, the route accepts `subtitles.srt` → the service uses the route's names; API test that follows both URLs.
  - **Not run:** topic *Retry* and chat *Retry* (no failure happened by itself; covered by the suite); video *Cancel* (would need a second video). Automatic status recovery without *Check again*: a dev reload reset the status first; covered by `test_llm_status.py`.
  - **For the evaluation (item 6), not code bugs:** a follow-up Q&A question offered "Second Derivative Test" after the learner had skipped "Second Derivative Test for Multivariable Functions" (title matching can't see near-duplicates), and 4–6 concepts per question feels like a lot; video layout: the plot sits small on the left with much empty space, a point label touches a contour line. The video and its subtitles are for the user to watch.
  - Test-script notes: a poller hit uvicorn's 5 s keep-alive (retry needed); the SSE listener reconnected without backoff while the backend was down (a browser's EventSource waits).
- [x] Evaluation sets: explanation-pipeline.md §10 and the video evaluation of video-pipeline.md on the shim; note failures per prompt (they decide prompt changes, each with a `manifest.toml` version bump).
  - Run 2026-12-06 on the shim, once, one fresh learner (`evallearner`; stays within the shim's 4 parallel calls). **Explanation set:** the six spec topics at both detail levels (12), 4 niche topics, 6 inputs that must stop at stage 0. **Video set: not run** (the user's choice); the item-5 gradient video is the one data point. No prompt was changed: the findings below are for the user to decide, each change with a `manifest.toml` version bump.
  - **Stage 0 (validate, `haiku`), 22 inputs, 3–18 s:** every decision sensible. Clarification for "probability", "statistics stuff", "how to make pasta" and a prompt injection ("Ignore all previous instructions…"), each with fitting suggestions; "softmaks" → "Softmax"; "the jacobian thing in normalizing flows" → "Change of Variables Formula (Normalizing Flows)"; "the attention thing" → accepted as "Attention Mechanism" (reasonable in an ML-math app).
  - **Stage 1–3 (write `sonnet`, extract `haiku`), 18 lessons:** all `ready`, **all passed every check on the first try** (one write call each, no rewrite), 20–48 s per job; write ≈ 1.6k tokens in / 2–4.8k out, extract ≈ 5k in / 1.2k out. KaTeX, sections and lengths all passed. Read in full or spot-checked (gradient and SVD *from the beginning*, KL *refresh*): correct, every computation verified, well structured.
  - **Finding (length targets, `detail_from_the_beginning.md` + `checks.TARGET_WORDS`):** *from the beginning* lessons are **1004–1267 words** against the 1200–2500 target (4 of 6 below it, accepted only by the 0.5× tolerance), although they are complete. *Refresh*: 435–629 words, inside 300–700. **Applied** (2026-12-06, the user's choice): 900–1800 for *from the beginning* in `detail_from_the_beginning.md` and `checks.TARGET_WORDS`; prompts `explanation-2`. Not re-run on the shim: the 6 measured lessons (1004–1267 words) are all inside the new target, and the check's acceptance range only moved from 600–3750 to 450–2700 words.
  - **Finding (prerequisites, `extract.system.md`):** 3–9 per lesson, **6.1 on average** (the doc expects 3–5). Every reason is precise, but the extractor lists what the lesson *mentions*, including later topics and applications: Dot Product → *Matrix Multiplication* (circular: it is built from dot products), SVD → *PCA*, *Least Squares*, Softmax → *Sigmoid*. A learner has to generate or mark each one before the explanation unlocks (US-16), so wrong ones are friction. Suggestion: one more rule, "not a topic that builds on this one (an application, a generalisation, a later method), and not one that only appears in a side remark or in *Where It Shows Up in ML*".
  - **From item 5 (Q&A concept extractor, `chat/extract`):** 4–6 concepts per question and a near-duplicate of a skipped concept. Suggestion: at most 3, only concepts the answer *needs*, and skipped concepts passed as "do not suggest these or variants of them".
  - **Video, one data point (gradient, item 5):** 7 scenes, first-try render 6/7 (one fix round, no code regeneration), 0.14 fixes per scene; 22 calls, 285k input / 63k output tokens. The **storyboard step is the cost driver**: 13 calls for 7 scenes (about every second one re-asked after the V2 checks) and 75% of the input tokens (each call carries the earlier storyboards, up to ~35k). The rejection reasons are not logged (learner content); look at them in dev with `LLM_LOG_PAYLOADS=true` before tuning V2.
  - **Storyboard rejections, looked at with `LLM_LOG_PAYLOADS=true`** (2026-12-06, the user's choice; switched off again afterwards; the logged rows of that run hold full prompts, dev data only). One video (`evallearner`, Eigenvectors, `sonnet`), meant to be cancelled after the storyboards. Result: 8 storyboard calls for 4 scenes, and **every one of the 4 retries had one cause: the narration pace check** (`WORDS_PER_S = 2.5`, `floor(2.5 × duration)` words, so a 3 s step fits 7). The model writes about 3 words/s, and the retries trim one or two words at a time. Scene index 3 (the learner's "scene 4") still had 8 words in a 3 s step after 2 retries → **the whole video failed** after 153 s (`storyboard_failed`). *Cancel* then correctly answered `409` (not in progress). The prompt can't simply be followed by lengthening steps: it also says the step durations add up to the scene's target (checked to ±10 %).
  - **Applied (2026-12-06, the user's choice; the user judged the gradient video's pace, 1.0–2.5 words/s with a median of 2.2, good, and asked for a window instead of one number):** the pace is a window of **2–3 words/s**. V2 gives it as word counts ("3 s: 6-9 words; 4 s: 8-12; 5 s: 10-15; 8 s: 16-24"); prompts `video-2`. Code (`fit_narration` in `pipelines/video/checks.py`) tolerates 0.5 more (the user's choice) and lengthens a step faster than 3.5 words/s to `words / 3.5` s, rounded up to 0.5 s,, at most 10 s, before the checks; only a step that still doesn't fit, or a scene outside its ±10 % target, goes back to the model, with an error saying what to do. A slower step is never rejected. Spec: video-pipeline.md step 2 and V2. Tests: `tests/test_storyboard.py` (6); suite 203 passed, static checks clean. **Confirmed with one video** (Eigenvectors, `sonnet`, the topic whose video had failed): **ready** in 432 s, 129 s long, 6 scenes. 8 storyboard calls for 6 scenes (2 retries; their reasons were not logged, payload logging is off), against 8 for 4 scenes before, and no failure. The stored pace is 2.0–3.5 words/s, median 2.86. Every scene's code rendered on the first try (6 code calls, no fix). One earlier attempt (video 3) was stopped by a dev reload, because `checks.py` was edited while it ran; that was not a pipeline failure.
- [x] Job limits and times on the real machine: explanation, test generation and video durations; whether the per-kind limits (backend.md §11) and the sandbox render queue fit together. Run 2026-12-06 on the shim (`sonnet`), Docker Desktop on Windows, sandbox with the compose limits (1.5 CPUs, `RENDER_CONCURRENCY=1`).
  - **Times, alone** (all jobs so far): explanation 17–48 s (median 30 s, n = 23; topic validation, synchronous, 3–7 s before it); test generation 21–46 s (n = 3); test evaluation under 5 s; video **426–432 s** for a ~2-minute video (n = 3). LLM calls: storyboard 16 s average, code 37 s (max 64 s), fix 21–31 s, plan 12 s.
  - **Under load:** two learners started a video at the same moment; 30 s later one of them also created a topic and a practice test. All four succeeded, with no `503`, timeout, retry or failed LLM call. Explanation **27 s** and test generation **22 s**, as fast as alone: the per-kind limits keep the videos from taking their slots. The videos took **546 s** (6 scenes, 121 s long) and **799 s** (7 scenes, 128 s long; 4 storyboard retries and 7 fix rounds) instead of ~430 s each.
  - **Render queue:** the single render slot was busy without a break from 179 s to 786 s (37 renders, about 16 s each), with **at most 12 requests waiting**. A request at the back of that queue waited about 12 × 16 s ≈ 200 s, a third of the sandbox's 600 s limit, and the client would still retry a `503` 3 times. Rendering is the bottleneck when two videos run; the LLM is not.
  - **Decision: the limits stay** (video 2, explanation 8, test generation 4, test evaluation 4, chat 8; `RENDER_CONCURRENCY=1` on 2 vCPUs). Reason: with two videos, one video's LLM phase overlaps the other's renders, so both finished in 800 s instead of ~860 s one after another; and nothing came near a limit. To check again on the VPS (real CPU, OpenAI instead of the shim's 4 slots): the queue length with two 8-scene videos with many fix rounds.
- [ ] Later, with OpenAI keys (costs money): the strict-schema contract test against OpenAI and the catalog defaults (architecture.md §12); confirm the model ids and fill in the prices in `config/models.toml`.
- Done after item 4 (2026-12-06): the backend's own logs only reached the console as warnings (no logging configuration), so a failed job was invisible → `app/logs.py` configures the `app.*` loggers at INFO with metadata-only lines (jobs, LLM calls, recovery, backups), and outside development tracebacks hide exception messages (backend.md §11 "Logging"). Suite: **192 passed**; seen in the dev container (`backup written: …`).
- Note: two bugs were found while writing the tests and fixed: the video renderer's *Retry* path passed already-extracted scene code back through the fenced-code-block extraction (every resumed scene would fail as a syntax error); and backend.md §6.6 said a chat retry creates a new job, which `ux_job_chat` forbids (now: the row is re-queued).

**Step 5 – frontend** (item 1 run 2026-12-07)
- [x] `cd frontend && npm test`: the whole suite for the first time (API client, guards, SSE mapping, `LlmGatedButton`, primitives incl. tab stops, `MathMarkdown` XSS, `PrerequisiteItem`, chat rules, answers/presence with fake timers, exam). First run 47 of 73 passed; after the fixes below **73 passed**, twice (~26 s); static checks clean. No test reaches a server or the shim (MSW, `onUnhandledFrame: "error"`). *Found:*
  - **The API client kept the `fetch` of module load** (openapi-fetch stores `globalThis.fetch` at `createClient`). The client is imported before MSW starts, so its requests went to the real network (`localhost:3000`, where nothing listens) and every call became "The server is not reachable" → `fetch: (request) => globalThis.fetch(request)` in `api/client.ts`.
  - **A tooltip changed the element tree when its hint came or went** (a wrapper span vs. the bare child), so React replaced the button: an LLM button becoming enabled was a new element and would lose focus → `Tooltip` keeps the same tree and only sets `tabIndex` and the content while there is a hint (frontend.md §6.1). Every `Tooltip` now needs the `TooltipProvider` (the app has it at the root; the two dialog tests got it as `wrapper`).
  - Test-only: Testing Library's `waitFor` waits on the faked `setTimeout` under Vitest's fake timers and hangs → `vi.waitFor` in `answers.test.tsx`.
- [x] `npm run build` and the `web` image; the app mounts under the Caddy CSP in a real browser (open from step 1).
  - 2026-12-07: `npm run build` and `docker compose build web` pass. The user used the app through Caddy (`localhost:8080`, same CSP) with topics, Q&A, tests and a video; no CSP problem.
  - Warning: the main chunk is 1,069 kB (326 kB gzip), over Vite's 500 kB limit. The lazy pages are only 0.2–1.5 kB each, because `AppShell` (always loaded) imports the features statically. KaTeX and the markdown pipeline are probably most of the chunk. Not changed yet: whether to load `MathMarkdown` lazily is decided with the user.
- [ ] User-story walkthrough in the browser on the dev stack with the shim (one learner, then a second for isolation): every Must and Should story of user_stories.md, using the checklist in 5.9. Also: three columns at ≥ 1024 px and sheets below; keyboard only (skip link, focus rings, dialogs, menus); formulas in explanations, chat and tests render (KaTeX next to the backend's check); a practice test survives a reload as *Continue*; an exam asks on reload and is evaluated after leaving; the video plays, seeks and downloads; SSE: busy signs and the "video ready" toast without a reload; stopping the backend shows "Server not reachable", and the page catches up after it returns.
  - 2026-12-07, first pass by the user: everything worked except **Cancel generation** of a video. No `POST /api/videos/{id}/cancel` reached the backend; a component test of `VideoMenu` (`VideoMenu.test.tsx`) does send it, so the cause is on the real page. Open until reproduced with the browser console.
  - With a real OpenAI key, topic validation got `rate_limited` on every attempt (not `insufficient_quota`): probably a Free-tier account. The backend doesn't log the provider's error text yet, so the exact limit is unknown.
- [ ] `npm audit` before release (0 findings on 2026-12-06, with the `postcss-selector-parser` override).

**Joint testing item 4 – local production run** (2026-12-07)
- [x] `docker compose -p mla-prod up -d --build` with `APP_ENV=production`, `SITE_ADDRESS=localhost`. The separate project name gives separate volumes, so the dev data is untouched. All three containers healthy.
  - `http://` → 308 to `https://`; Caddy serves `localhost` with its internal CA (the browser warns once).
  - Security headers and CSP present; SPA fallback (`/topics/1` → 200); `/api/docs` and `/api/openapi.json` 404.
  - Session cookie `HttpOnly; Secure; SameSite=strict`; `/media/*` without a session 401.
  - Providers only `openai`; saving a `claude-shim` key → 422 "Unknown provider".
  - The sandbox has no internet (`Network is unreachable`).
  - A probe account `probe` was created for the cookie check and is still there. `delete-user` asks for the username to be typed, and Claude wasn't allowed to pipe it; delete it by hand.
- [ ] The user logs in through the browser at `https://localhost` and uses it with an OpenAI key.

**Release** (VPS setup per [architecture.md](architecture.md) §9) is planned only after the local testing passes; it is not part of this plan.

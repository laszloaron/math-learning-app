# System architecture

> **Status: decided for v1** (2026-12-05, second version). This replaces the self-hosted design, where every learner ran the whole app on their own machine with their Claude subscription. Pipeline details are in [explanation-pipeline.md](explanation-pipeline.md), [test-pipeline.md](test-pipeline.md) and [video-pipeline.md](video-pipeline.md); the database and the backend classes are in [backend.md](backend.md).

## 1. Key decisions

| # | Decision | Reason |
|---|---|---|
| D1 | **A hosted web app on one server**: a Hostinger VPS (Ubuntu) running Docker Compose, behind Caddy with HTTPS on the owner's domain. | Learners only need a browser. The earlier self-hosted design made every learner install Docker and run servers, and every way of joining a hosted site to a server on the learner's machine (a tunnel, a relay in the browser) added more complexity than it removed (§11). A VPS has a public IP, so no tunnel is needed. |
| D2 | **Each learner brings their own LLM API key** (OpenAI in v1). The key is stored encrypted on the server and used only by the backend. | The owner pays only for the server, not for the learners' usage. OpenAI has very cheap models (e.g. `gpt-5-nano`) that are good enough for the simpler steps. |
| D3 | **Only the backend calls the LLM.** The browser never sees a key, a prompt or a raw model response. | Test answer keys must not reach the browser, and the pipelines are Python. A key sent to the browser could be copied by any script on the page. |
| D4 | **Local accounts, invite-only.** Username + password, server-side sessions. The owner creates one-time invite links with a CLI command; there is no public sign-up. | Several learners share the server, and each must see only their own data (US-01). Invite-only, because the server's CPU (video rendering) is the owner's cost. |
| D5 | **One provider interface over the OpenAI Chat Completions API**, through the official `openai` SDK. A provider is a `base_url` plus the models it offers in the model catalog (§5). | Many providers accept this API format (OpenRouter, DeepSeek, Ollama, Gemini's compatibility endpoint), so adding one later is mostly config. Chat Completions, not OpenAI's newer Responses API, because the compatible providers implement Chat Completions. |
| D6 | **For development, the Claude Code CLI is wrapped as an OpenAI-compatible server** (`llm-shim`), which runs on the developer's machine. The backend calls it through the same `openai` SDK with a different `base_url`. It is never deployed. | Development runs on the developer's Claude subscription at no per-token cost, and dev and production run **the same backend code**. A Python class imitating the SDK would have to copy its large typed interface and could break silently on every SDK update. |
| D7 | **The learner chooses the model for the critical steps** (those that decide the quality of the result) in each config panel. Helper steps use default models that the learner can change in the settings (§5). | Model choice matters most in a few steps (explanation, video planning and code, test generation, the Q&A answer). A dropdown for every LLM step would mean about 15 settings per generation. |
| D8 | **One sandbox container for all generated code** (Manim scenes and the numerical test solutions). It gets **no shared volume**: inputs and outputs travel over HTTP. | Both run untrusted, LLM-written Python. Now several learners share the server, so code rendered for one learner must not be able to read another learner's videos. |
| D9 | **No job queue service** (no Redis/Celery). Jobs are asyncio tasks in the backend, with their state in the database. | A small app: jobs mostly wait on LLM calls, and the CPU-heavy rendering already runs in the sandbox. A queue would add two containers and serialization for no gain. Revisit with many concurrent users. |
| D10 | **SQLite** through SQLAlchemy, with Alembic migrations, plus a daily backup. | One backend process and a small number of learners: SQLite's single writer is enough, and there is no database server to run. SQLAlchemy keeps a later move to Postgres a config change. |
| D11 | **Server-Sent Events** for live status (loading signs, "video ready"). | Updates only flow server → client. One stream covers every topic in the sidebar, which polling per topic can't do as cheaply. WebSockets would add a protocol we don't need. |
| D12 | **No MCP server.** The web app is the deliverable. | Decided by the owner. The service layer stays clean, so a thin MCP wrapper can be added later. |

### Risk: the server holds the learners' API keys

A learner who saves a key trusts the server's owner: the server must be able to decrypt the key to use it, so whoever controls the server can read it. The design keeps this risk as small as possible, but can't remove it:
- Keys are encrypted at rest (Fernet), with the encryption key in the server's `.env`, not in the database. A copy of the database or a backup alone doesn't reveal keys.
- A key never leaves the backend: never sent to the browser (only its last 4 characters are shown), never logged, never passed to the sandbox.
- The learner can replace or delete the key at any time; deleting the account deletes it.
- The app tells learners to create a **separate OpenAI project key with a spending limit** for it, so a leaked key has a bounded cost.

## 2. Containers and network

```mermaid
flowchart LR
    B["Learner's browser"] -- "HTTPS (443)" --> WEB
    subgraph vps["Hostinger VPS: docker compose"]
        WEB["web<br/>Caddy: HTTPS, built React app,<br/>proxies /api, /media"] --> BE["backend<br/>FastAPI + pipelines + jobs<br/>SQLite"]
        BE -- "HTTP, internal only" --> SB["sandbox<br/>Manim CE, LaTeX, ffmpeg,<br/>NumPy, SymPy"]
        BE --- DATA[("volume: data<br/>app.db, backups")]
        BE --- MEDIA[("volume: media<br/>videos")]
    end
    BE -- "HTTPS, learner's key" --> OAI["OpenAI API"]
    subgraph dev["Developer machine (dev only)"]
        SHIM["llm-shim<br/>OpenAI-compatible API<br/>around the Claude Code CLI"] --> ANT["Anthropic<br/>(developer's subscription)"]
    end
    BE -. "dev only: host.docker.internal:8001" .-> SHIM
```

| Service | Containerized | Image | Why |
|---|---|---|---|
| `web` | yes | `caddy` + the built frontend | Serves the static app, proxies `/api` and `/media` to the backend (one origin, no CORS), and gets and renews the HTTPS certificate from Let's Encrypt by itself. |
| `backend` | yes | Python 3.12 slim | API, pipelines, jobs, database, LLM calls. |
| `sandbox` | yes | `manimcommunity/manim:v0.22.1` (Manim CE 0.22.x, pinned) + SymPy | LaTeX, Cairo and ffmpeg are hard to install natively. It runs untrusted code, so it needs isolation anyway. |
| `llm-shim` | **no**, dev only | runs on the developer's machine with `uv run` | It needs the developer's logged-in `claude` CLI, which lives on the host (§3). |
| Database | **no**, a file | — | SQLite is a library inside the backend (D10). |
| Job queue | **no** | — | D9. |
| Frontend dev server | **no**, dev only | Vite on the host | Fast hot reload; see §9. |

### Networks and ports

| Network | Members | Internet | Purpose |
|---|---|---|---|
| `app` | web, backend | yes | Normal traffic. The backend needs internet to reach the LLM provider. |
| `sandbox_net` | backend, sandbox | **no** (`internal: true`) | Generated code can't reach the internet, the provider or the web container. |

- **Production:** only `web` publishes ports: 80 (Let's Encrypt check, redirect to HTTPS) and 443. The VPS firewall allows only 80, 443 and SSH (key login only).
- `backend` and `sandbox` publish **no ports**.
- **Dev:** `compose.dev.yaml` publishes `web` on `127.0.0.1:8080` (plain HTTP) and the backend on `127.0.0.1:8000` (Swagger UI), both on the loopback interface only.

### Volumes

| Volume | Mounted in | Contents |
|---|---|---|
| `data` | backend | `app.db` (SQLite, WAL mode), `backups/` |
| `media` | backend only | final videos and `.srt` files, under `videos/<video_id>/` |
| `caddy_data` | web | HTTPS certificates |

The sandbox has **no volume**, not even a LaTeX cache. A shared writable cache would let generated code for one learner overwrite a cached formula, which would then show up, silently wrong, in another learner's video. Each run compiles its formulas in its own temp directory (a few seconds per scene); details in [sandbox.md](sandbox.md) X6.

## 3. llm-shim (development only)

A small FastAPI app on the developer's machine that **behaves like the OpenAI API** for the calls the backend makes, and answers them with the Claude Code CLI. The backend's provider code is the same in dev and production; only `base_url`, key and model names differ.

### API (the subset the backend uses)

| Endpoint | Does |
|---|---|
| `POST /v1/chat/completions` | Runs one CLI call (below). `model`, `messages[]` (`system`, `user`, `assistant`) and optional `response_format: {type: "json_schema", json_schema: {schema}}`. Returns an OpenAI-shaped response: `choices[0].message.content` (the JSON text for structured output) and `usage`. |
| `GET /v1/models` | Lists the Claude models the CLI accepts (`sonnet`, `opus`, `haiku`). |

- **Errors are OpenAI-shaped:** `{"error": {"type", "message", "code"}}` with `401` (CLI not logged in), `429` with `code: "insufficient_quota"` (subscription limit reached: not retried, it resets in hours), `429 rate_limit_exceeded` (transient), `504` (timeout) or `500` (CLI error). The backend's error handling, including the learner's LLM status, is therefore exercised in dev too. Full table: [llm-shim.md](llm-shim.md) §5.
- **Not supported:** streaming, image input (so V5 can't be tested in dev), `temperature` (ignored).
- **Stateless:** every request carries the full `messages[]`; nothing is kept between calls.

### Implementation

Each request is one CLI call:

```
claude -p --output-format json --model <model>
       --system-prompt-file <tmp>/system.txt
       --tools "" --safe-mode --strict-mcp-config --permission-prompts none
       --no-session-persistence
       [--effort <level>]                # from reasoning_effort
       [--json-schema <schema>]          # only with response_format json_schema
```

- **The messages go on stdin** as a transcript: the CLI's print mode takes one prompt. Using stdin also avoids the OS limit on argument length.
- `--system-prompt-file` **replaces** Claude Code's own coding-agent prompt; a file, because the V3/V4 system prompt can approach the Windows command-line limit. `--tools ""` turns off all tools, so the CLI behaves as a plain model call. `--safe-mode` turns off CLAUDE.md, skills, plugins, hooks and MCP in one flag, and `--strict-mcp-config` keeps MCP off. `--permission-prompts none` means nothing can wait for an approval. `--no-session-persistence` keeps no sessions. `reasoning_effort` maps to `--effort`; `temperature` and output limits are ignored (the CLI has no flags for them).
- **Never use `--bare`:** bare mode doesn't read the CLI's login.
- The CLI runs in an empty temporary working directory. It is started through `shutil.which("claude")`, which must find the **native executable**: a `claude.cmd` / `.bat` wrapper is refused at startup, because `cmd.exe` limits the command line to 8 191 characters and re-parses JSON characters (`"`, `<`, `>`, `|`, `&`, `^`).
- `ANTHROPIC_API_KEY` is removed from the CLI's environment: if set, the CLI would bill that key per token instead of using the subscription.
- **Authentication:** the developer's normal `claude` login on their machine. The shim never sees or stores a token.

### Protection

The shim listens on `127.0.0.1:8001`, so other machines can't reach it. But any web page open in the developer's browser could still send it requests and spend the subscription. So:
- every request must carry `Authorization: Bearer <SHIM_API_KEY>`, a random value from the dev `.env` (the `openai` SDK sends its `api_key` this way anyway);
- any request with an `Origin` header is refused. Browsers add one to cross-origin requests; the SDK never sends one;
- the `Host` header must be `127.0.0.1:8001`, `localhost:8001` or `host.docker.internal:8001`, which blocks DNS rebinding (a web page making the browser treat `127.0.0.1` as its own site).

Design details (API mapping, concurrency, tests): [llm-shim.md](llm-shim.md).

A contract test runs the installed CLI once and checks the fields of its JSON output that the shim reads.

## 4. sandbox

Runs all generated code. A small FastAPI app inside the Manim image.

| Endpoint | Does |
|---|---|
| `POST /python/run` | Runs a test question's `solution_code` (NumPy/SymPy) and returns the scalar result or a structured error. |
| `POST /manim/render-latex` | Checks that one formula compiles (`MathTex`). |
| `POST /manim/render-scene` | Renders one scene from its code and storyboard at draft or final quality. Returns the video file, the step-end frames and a structured error report. |
| `POST /video/assemble` | Receives the scene files and `.srt` parts, joins them with ffmpeg, and returns the final video and `.srt`. |
| `GET /lesson/api` | Returns the helper library's API doc (`{{helper_api}}` in the V3/V4 prompts) and its `lesson_version`. The library that runs the code also documents it. |
| `GET /health` | Status, Manim version and queue lengths; used by the backend's `GET /api/health` and the compose healthcheck. |

**Generated code that fails is a normal result, not an HTTP error:** `200` with `{"ok": false, "error": {kind, …}}`, so the fix loop gets it as data. HTTP errors mean only that the sandbox itself failed (`400`, `413`, `503` busy, `500`), which the backend retries. Full API and design: [sandbox.md](sandbox.md).

**No shared volume (D8).** The backend sends everything a run needs in the request, and the sandbox returns the files in the response. The backend stores them under `media/videos/<video_id>/`. The sandbox keeps nothing after a request: each run works in its own temporary directory, which is deleted at the end.

**Isolation:**
- `sandbox_net` is `internal: true`: no internet access.
- Non-root user, read-only root filesystem, `tmpfs` for `/tmp`, and compose limits for CPU, memory and number of processes.
- Each run is its own subprocess in its own temp directory, with a timeout. On timeout the whole process group is killed.
- Render concurrency is low (default 1 on a 2-vCPU VPS, 2 on 4 vCPU), because rendering is CPU-bound.
- The sandbox never receives an API key, the database or another learner's files.
- **LaTeX is code too** (the formulas come from the LLM): TeX file access is restricted with `shell_escape=f`, `openin_any=p` and `openout_any=p`, so `\write18` and `\input{/etc/passwd}` fail.
- Code checks (AST allowlists) give fast, clear errors but are **not** the security boundary: the container is (sandbox.md X1).

**Threat model:** the code is written by an LLM. A learner influences it only indirectly: the video prompt reaches the planner and storyboard steps (V1, V2), never the code step (V3) ([video-pipeline.md](video-pipeline.md)). The risks are buggy code (endless loops, huge memory use) and code steered into doing something else. The sandbox has nothing worth taking: no network, no secrets, no stored data. **Residual risk:** two runs at the same time share the container and the same user, so one could read the other's temporary files (scene code and storyboards of a math video). This is accepted; per-run users or containers would cost more than the data is worth. **Rejected:** a fresh container per run started through the Docker socket. Mounting the Docker socket gives that service root on the host.

The **helper library** (`lesson`, see [video-pipeline.md](video-pipeline.md)) lives in the sandbox, because that is where it runs.

## 5. Backend

### Layers

```
api/        HTTP only: routers, request/response schemas. No business logic.
services/   Use cases and state transitions (create topic, unlock, cancel video, evaluate test, accounts, keys).
pipelines/  LLM workflows: explanation, test, video, chat, plus shared parts (concept extractor).
domain/     Pure rules used by services and pipelines (titles, test mix, number parsing, transitions).
llm/        Provider, model catalog, key vault, per-learner status.
sandbox/    SandboxClient: typed HTTP client for the sandbox.
jobs/       Background job runner and job state.
events/     In-process event bus feeding the SSE stream.
db/         SQLAlchemy models, views, repositories, Alembic migrations.
prompts/    Versioned prompt templates (files, not Python strings).
```

Dependencies point downwards only: `api → services → pipelines → llm / sandbox`, with `domain/` usable from everywhere. Pipelines receive their LLM and sandbox clients as interfaces, so tests use fakes and never call a real model. Details: [backend.md](backend.md) §5–§6.

### LLM provider

```python
class Prompt(BaseModel):
    system: str
    messages: list[Message]          # role: "user" | "assistant", content: str
                                     # (an image part is added only if V5 is built)

class StepLLM(Protocol):             # what a pipeline sees: one step, model already chosen
    async def generate(self, prompt: Prompt) -> str: ...
    async def generate_structured(self, prompt: Prompt, schema: type[T]) -> T: ...
```

- **One provider class, `OpenAICompatProvider`**, wraps `openai.AsyncOpenAI(base_url, api_key)` and calls `chat.completions.create`. Structured output uses `response_format={"type": "json_schema", "json_schema": {"name", "strict": true, "schema"}}`, and the result is validated with Pydantic.
- **Providers are config:**

| Provider | `base_url` | Key | Where |
|---|---|---|---|
| `openai` | `https://api.openai.com/v1` | the learner's key | **production, v1** |
| `claude-shim` | `http://host.docker.internal:8001/v1` | `SHIM_API_KEY` | **dev only**, enabled by `ENABLE_DEV_SHIM=true` |
| others later (OpenRouter, DeepSeek, Ollama, …) | their compatible endpoint | the learner's key | a catalog entry + `base_url` |

- **A provider client is built per learner and job** from the learner's decrypted key; it is never shared between learners.
- **Strict structured output:** OpenAI's strict mode accepts only part of JSON Schema (every property `required`, `additionalProperties: false`, null through a type union, a limited set of keywords). All schemas in the pipeline docs are written to that subset. A contract test sends every schema to each enabled provider. Limits like `maxItems` are still enforced again in code, because not every provider enforces them.
- **Generation settings per model:** the GPT-5 models don't accept `temperature`; they take `reasoning_effort`. The catalog records what each model supports, and the provider sends only those settings. The temperature values in the pipeline docs apply only to models that accept one.
- **The provider layer owns the call handling:** timeout, concurrency limits, Pydantic validation, retries, error mapping, the `llm_calls` log and the learner's status. The SDK's own retries are turned off (`max_retries=0`), so the retry policy is in one place: our code, which knows that `insufficient_quota` must not be retried.
- **Concurrency limits:** **per learner** (default 4 calls at once; each key has its own rate limit, so one global limit would make learners wait for each other for nothing) and a **global** cap (default 16) that protects the server.
- **Retries live in the provider layer only, with one rule for every step:** transient errors (timeout, rate limit, 5xx) are retried up to 3 times with backoff; a schema error (invalid JSON or failed Pydantic validation) is retried once. `key_invalid` and `quota_exceeded` are never retried. Check-driven retries ("the explanation failed the checks") live in the pipelines. These are different loops and stay separate.
- **Own thin adapter, not LiteLLM or PydanticAI:** with one API format (D5), the official SDK is the whole adapter.

### Model catalog and model selection (D7)

**The catalog** (`backend/config/models.toml`) lists the models the app supports: `id`, `provider`, `label`, `tier` (`small` | `strong`), `structured_output`, `vision`, `temperature` (accepted or not), `reasoning_effort` (accepted or not), `recommended_for` (the panels where the model is known to work well, shown as a mark in the dropdown, e.g. for video code), and the input and output price per million tokens. It exists because a provider's model list (`GET /v1/models`) includes embedding, audio, image and moderation models and says nothing about capabilities or prices. **A model dropdown shows the catalog models that the learner's key can use** (catalog ∩ the key's `GET /v1/models`).

**Which steps use which model:**

| Config panel | The learner's selected model (critical steps) | Default helper model (settings page) |
|---|---|---|
| New topic | stage 1: explanation writing | stage 0: validation; stage 3: prerequisite extraction |
| Video | V1 planner, V2 storyboard, V3 coder, V4 fixer | V5 visual review (needs a `vision` model; **not in v1**, [video-pipeline.md](video-pipeline.md)) |
| Test | P1/P2 generator | P3 MC solver, P4 theory checker, P5 judge |
| Q&A | the answer | the concept check (US-35) |
| — | | topic suggestions (US-08) |

- Each panel's dropdown is preselected with the learner's last choice for that panel.
- Helper steps are grouped in the settings into two defaults: **"small tasks"** (validation, extraction, concept check, suggestions) and **"checking and grading"** (MC solver, theory checker, judge, visual review). Initial values come from the catalog (the cheapest `small` model of the key's provider).
- **The chosen model is stored on the resource** (topic, video, test, chat answer). *Retry* uses the same model, and every result can be traced to the model that produced it.
- Defaults in the catalog are chosen **by measuring** on the evaluation set (the six spec topics). Cheap models probably need more fix rounds for Manim code; the catalog labels should say which tier a model is.

### API keys

- Table `user_api_keys` (one key per learner in v1): provider, the encrypted key, its last 4 characters, status, `verified_at` ([backend.md](backend.md) §3.0).
- **Saving a key verifies it** by calling `GET /v1/models` with it, which costs nothing. An invalid key is not saved.
- Encryption: `cryptography.fernet` with `APP_ENCRYPTION_KEY` from `.env`. Changing that key makes every stored API key unreadable (learners must re-enter them); this is the recovery path if it ever leaks.
- **The learner picks the provider** when entering a key; the key's prefix only preselects a suggestion. Prefixes are not unique (several providers use `sk-`).
- A job that finds the key deleted or rejected fails with the matching message; *Retry* works once the key is fixed.

### Conversations (Q&A panel)

**The backend owns the conversation.** The provider is stateless and only ever sees a message list; for every new question the chat pipeline builds the `Prompt` from the database: system prompt + the topic's explanation, then the stored visible question/answer pairs, then the new question. Concept-check calls (US-35) are separate calls with their own prompt and are never sent back as conversation history. Tables and the held-answer flow: [backend.md](backend.md) §3.5 and §6.6.

### LLM status (per learner)

The learner always sees whether *their* LLM access works.

| Status | Meaning | Hint shown to the learner |
|---|---|---|
| `connected` | Key saved and the last check or call succeeded | — |
| `no_key` | No key saved | "Add your API key in the settings." |
| `key_invalid` | The provider rejected the key (`401`) | "Your API key was rejected. Check it in the settings." |
| `quota_exceeded` | No credit left (`429` with `insufficient_quota`) | "Your OpenAI account has no credit left. Add credit or raise the project's limit." |
| `rate_limited` | Still rate-limited after the retries (`429`) | "The provider is rate-limiting your key. Try again in a minute." |
| `provider_unreachable` | Connection error or `5xx` after the retries | "The LLM provider can't be reached right now. Try again later." |

- **Sources:** saving or verifying the key, and the result of every real call. A key is re-verified when the learner opens the app if the last check is older than 10 minutes (listing models is free).
- **Recovery without a reload (US-39).** While the status isn't `connected`, every LLM button is disabled, so no real call can report that the problem is gone. So:
  - `rate_limited` and `provider_unreachable` are short-lived: the backend re-checks the key itself (`GET /v1/models`) with backoff (30 s, 1, 2, 5 min, then every 5 min) while the learner has an open SSE connection, and sends the new status as an SSE event.
  - The status popover has a **Check again** button (`POST /api/llm/status/check`) for every status.
  - `quota_exceeded` can't be detected by a check: listing models works even without credit. So a check never sets it; it is cleared only by *Check again* (the learner says "I added credit") or by saving a new key, and the next real call sets it again if the credit is still missing. For the same reason a newly saved key with no credit shows `connected` until its first real call. Accepted.
- Kept in memory per learner in the backend (`llm/status.py`); every change is sent as an SSE event to that learner only.

### Jobs

- Each long operation (explanation, video, test generation, test evaluation, chat answer) is a row in a `jobs` table and runs as an asyncio task. Details: [backend.md](backend.md) §3.7, §6.4.
- **Stage outputs are saved after every stage**, so *Retry* resumes from the failed stage instead of starting over (US-24, US-38).
- **Cancel** (US-21, deleting a topic) cancels the task. The cancellation reaches the provider and sandbox calls through the dropped HTTP requests.
- **On startup**, jobs still marked `running` are set to `failed` with "interrupted", and the learner can retry them.
- Limits: **at most one active video per learner**, across all their topics (US-21, decided by the owner 2026-12-05; [backend.md](backend.md) §3.3); global limits per job kind protect the server.

### Data rules

- **Learner isolation:** every learner reaches only their own topics, videos, tests and chats; another learner's object answers `404` ([backend.md](backend.md) B10). Videos are served by the backend after an ownership check, never directly from the disk by Caddy.
- **Answer secrecy:** the test endpoints have separate response schemas, and the take-a-test endpoints read a database view without the key columns. An API test asserts that keys, rubrics and solution code never appear in a response before evaluation.
- **All LLM output is untrusted:** validated by Pydantic before it is stored, and rendered as Markdown with HTML disabled in the frontend.
- Every stored LLM result records its `prompt_version` and model.
- **Keys and learner content are never logged.** Full prompt logging (`LLM_LOG_PAYLOADS`) exists for development only and is refused at startup in production.
- Every state change goes through a service, which also publishes the event (§6). No other code changes the status fields.

## 6. Public API (browser ↔ backend)

REST + JSON under `/api`. FastAPI's OpenAPI schema is the contract; the frontend's TypeScript types are generated from it. Every route except `auth` and `health` requires a session.

| Area | Endpoints |
|---|---|
| Auth | `GET /api/auth/invites/{code}` (check an invite before showing the form), `POST /api/auth/register` (with invite code), `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me` |
| Account | `PUT /api/me/api-key`, `DELETE /api/me/api-key`, `GET/PATCH /api/me/settings` (default helper models; also the enabled `providers` a key can be saved for, so the dev shim appears only with `ENABLE_DEV_SHIM`), `DELETE /api/me` (delete the account, with the password) |
| Models | `GET /api/models` (catalog models available with the learner's key, grouped by tier) |
| Topics | `GET/POST /api/topics` (`POST` runs stage 0 first, see below), `GET/PATCH/DELETE /api/topics/{id}`, `GET /api/topics/{id}/delete-impact`, `POST /api/topics/{id}/retry`, `POST /api/topics/{id}/unlock`, `GET /api/topics/suggestions` |
| Prerequisites | `POST /api/topics/{id}/prerequisites/{pid}/open` (links an existing topic, or returns the prefill for a new one; a `POST`, because linking can unlock the explanation and start a queued video), `PATCH /api/topics/{id}/prerequisites/{pid}` (mark as known) |
| Videos | `GET/POST /api/topics/{id}/videos`, `POST /api/videos/{id}/cancel`, `POST /api/videos/{id}/retry` |
| Tests | `GET/POST /api/topics/{id}/tests`, `POST /api/tests/{id}/open` (starts or continues the test: sets `in_progress` and returns the questions without keys; a reopened exam answers `409` and is evaluated), `PUT /api/tests/{id}/answers`, `POST /api/tests/{id}/evaluate`, `GET /api/tests/{id}/result`, `POST /api/tests/{id}/retry`, `POST /api/tests/{id}/heartbeat`, `POST /api/tests/{id}/leave` (closing the page, US-28/29) |
| Q&A | `GET/DELETE /api/topics/{id}/chat`, `POST /api/topics/{id}/chat/messages`, `POST /api/topics/{id}/chat/messages/{mid}/continue` (US-35/36), `POST /api/topics/{id}/chat/messages/{mid}/retry` (a `failed` learner message), `POST /api/tests/questions/{qid}/explain` (US-31) |
| Live status | `GET /api/events` (SSE, only the learner's own events) |
| Files | `GET /media/videos/{id}/...` (ownership check; supports HTTP Range so the player can seek) |
| LLM status | `GET /api/llm/status` (the learner's status for the first page load; updates then come through SSE), `POST /api/llm/status/check` (*Check again*, §5) |
| Health | `GET /api/health` (whether the sandbox is reachable) |

- Long operations return **`202 Accepted`** with the resource in a `generating` state. The result arrives through an SSE event, and the client refetches the resource.
- **Creating a topic validates it in the same call.** `POST /api/topics` runs stage 0 ([explanation-pipeline.md](explanation-pipeline.md) §2) before anything is stored. A vague or non-math topic answers `422 { "error": { "kind": "needs_clarification", "message", "question", "suggestions" } }` and creates nothing. There is no separate validate endpoint: with two calls, the rule "validate before create" would sit in the client, and a client that skipped it could create an unvalidated topic.
- **`GET /api/topics/{id}` returns everything the topic page needs in one response:** the topic, its `prerequisites` (with the derived `state` from `v_prerequisite`), `lineage` (`{id, title}[]` from `v_topic_lineage`, the breadcrumb fallback), the busy flags (`explanation_busy`, `video_busy`, `test_busy`), `explanation_unlocked` and `error` (the job's learner message when `failed`). Videos and tests also carry `error` when they failed. The message is read from the job (backend.md B1).
- **Video, tests and Q&A need a shown explanation** (`explanation_unlocked`). Until then, creating a video or test, asking, retrying them and *Explain* answer `409`. A video requested at setup (US-11) is stored as `queued` and starts when the explanation is unlocked ([backend.md](backend.md) §6.6).
- A `failed` chat question is retried in place (`…/retry`). It reuses the stored question and model, so the history doesn't hold the same question twice.
- SSE events are small: `{ "type": "topic.updated" | "topic.deleted", "id": ... }`, `{ "type": "video.updated" | "test.updated", "id": ..., "topic_id": ... }`, `{ "type": "chat.updated", "topic_id": ... }`. They carry IDs, not data, so the REST endpoints stay the only source of the data. `topic_id` is there so the client knows which topic's queries to refetch and which topic a "video ready" notification (US-20) links to. The exception is `{ "type": "llm.status", "status": ... }`, which carries the status itself, because it is a single value with no other source.
- Errors use one body format: `{ "error": { "kind", "message" } }`.

## 7. Frontend

**Stack:** React + TypeScript + Vite, React Router, TanStack Query, `openapi-typescript` + `openapi-fetch` (generated, typed API client), `react-markdown` + `remark-gfm` + `remark-math` + `rehype-katex`, Tailwind CSS, Radix UI primitives (dialogs, popovers, selects), Zustand for cross-panel UI state, Vitest + Testing Library.

| Library | Reason |
|---|---|
| TanStack Query | Server state, caching, refetch when an SSE event arrives. Removes most hand-written loading and error state. |
| `openapi-typescript` | Types come from the backend contract, so they can't drift. |
| `react-markdown` + KaTeX | Explanations, questions and chat answers are Markdown + LaTeX. |
| Radix UI | Accessible modals and selects: the exam mode (US-29), confirmations, config panels, model dropdowns. Never the browser's own `confirm()`. |
| Zustand | A small store for UI state that several panels share (what is open on the right). Not persisted. |

**Rules:**
- **Server data only through TanStack Query hooks** (`features/*/api.ts`). Never copy it into Zustand or component state.
- **Never hand-write API types.** Regenerate them after a backend change (`npm run gen:api`).
- **One `<MathMarkdown>` component** renders all LLM text, with raw HTML disabled (XSS protection).
- **No business rules in the client.** The backend computes things like `explanation_unlocked` and the prerequisite states; the client shows them.
- Feature folders follow the epics (`auth`, `account`, `llm`, `topics`, `prerequisites`, `video`, `tests`, `chat`). `components/` holds only presentational components (props in, no data fetching); `pages/` holds one thin module per route. Details: [frontend.md](frontend.md) §4.
- One SSE connection for the whole app (`lib/events.ts`). It invalidates the matching queries, and all queries after a reconnect.
- **Pages:** login, register (opened from the invite link), the main three-panel app (new topic, topic, test result), the exam, settings (API key, default helper models, delete account). Without a session, every route redirects to login. Routes: [frontend.md](frontend.md) §2.
- **The exam is its own route outside the three-panel layout** (`/exam/:testId`). The sidebar and the Q&A panel aren't rendered, so they can't be used (US-29), and no lock flag has to be checked by every panel.
- **One `<ModelSelect>` component** (`features/llm/`, because it loads the models) for the model dropdown in the config panels (new topic, video, test, Q&A).
- **LLM status indicator**, always visible in the top bar (the exam route has no top bar; nothing there starts an LLM call): a coloured dot with the learner's status. Clicking it shows the hint and the *Check again* button (§5). While the status isn't `connected`, the buttons that start an LLM call (*Generate*, *Video*, *Test → Generate new*, *Send* in the Q&A panel) are disabled, with the hint as their tooltip. Reading existing topics, videos and results still works.
- If the SSE connection itself drops, the indicator shows "Server not reachable". The browser reconnects automatically.
- **The breadcrumb (US-17)** is the path the learner clicked through, kept in the router's history state (`location.state`), so *Back*, *Forward* and reload restore it without extra code. For a topic opened from the sidebar it falls back to the `lineage` from the backend.

## 8. Folder structure

```
math-learning-app/
├── AGENTS.md  README.md
├── compose.yaml            # production: web, backend, sandbox
├── compose.dev.yaml        # dev override: APP_ENV=development, bind mounts, reload, loopback ports, ENABLE_DEV_SHIM
├── .env.example            # APP_ENV, APP_ENCRYPTION_KEY, SITE_ADDRESS, limits; dev: SHIM_API_KEY
├── docs/
├── frontend/
│   ├── Dockerfile          # build with Node, serve with Caddy
│   ├── Caddyfile
│   └── src/
│       ├── api/            # generated schema types + client
│       ├── app/            # router, layouts (3 panels, exam), providers, UI store
│       ├── pages/          # one thin module per route (frontend.md §2)
│       ├── features/{auth,account,llm,topics,prerequisites,video,tests,chat}/
│       ├── components/     # presentational only: MathMarkdown, Dialog, Spinner, ...
│       └── lib/            # events (SSE), utilities
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml      # uv
│   ├── config/models.toml  # model catalog
│   ├── alembic/
│   ├── src/app/            # see backend.md §5
│   └── tests/
├── llm-shim/               # dev only, runs on the host
│   ├── pyproject.toml
│   ├── src/shim/           # main.py (3 endpoints), cli.py, schemas.py, ... (llm-shim.md §7)
│   └── tests/
└── sandbox/
    ├── Dockerfile          # FROM manimcommunity/manim:v0.22.1
    ├── pyproject.toml
    ├── src/sandbox/        # main.py, python_runner.py, manim_runner.py, assemble.py
    ├── lesson/             # helper library used by the generated scenes
    └── tests/
```

The services are **independent packages with no shared Python code**. Their contracts are the HTTP APIs, and these are small enough that duplicating a few request models costs less than coupling the services' releases.

## 9. Running

**Production (Hostinger VPS, Ubuntu):**
1. Point a domain (or subdomain) at the VPS with a DNS `A` record. Firewall: allow 80, 443 and SSH; SSH with keys only.
2. Install Docker, clone the repo, copy `.env.example` to `.env`: set `SITE_ADDRESS` (the domain) and `APP_ENCRYPTION_KEY` (generate it once; keep a copy outside the server). `APP_ENV` defaults to `production`, so a forgotten setting gives the safe behaviour (secure cookies, no dev shim, no payload logging); only `compose.dev.yaml` sets `development`.
3. `docker compose up -d --build`. Caddy gets the HTTPS certificate on the first request.
4. Create an invite and send the link to the learner: `docker compose exec backend python -m app.cli create-invite`.
5. Other admin commands: `reset-password <username>`, `delete-user <username>`.

**Backups:** the backend writes a daily SQLite backup (`VACUUM INTO`) to `data/backups/`, keeping the last 7. Copy them off the server regularly (e.g. `rsync` from another machine). The videos can be regenerated and are not backed up. **Without `APP_ENCRYPTION_KEY` a backup's API keys can't be read**, which is intended; the learners would re-enter them.

**VPS size:** Manim is the bottleneck. 2 vCPU / 4 GB works with render concurrency 1; 4 vCPU / 8 GB allows 2.

**Development:**
1. Start the shim on the host: `cd llm-shim && uv run shim` (needs a logged-in `claude` CLI; listens on `127.0.0.1:8001`).
2. `docker compose -f compose.yaml -f compose.dev.yaml up` runs the backend with `uvicorn --reload` on a bind mount, plus the sandbox and `web`. `ENABLE_DEV_SHIM=true` adds the `claude-shim` provider; the dev learner saves `SHIM_API_KEY` as their key with provider `claude-shim`.
3. The frontend runs on the host with `npm run dev`. Vite proxies `/api` and `/media` to `localhost:8000`.
- On Windows, file-change events don't reach containers through bind mounts, so the dev override sets `WATCHFILES_FORCE_POLLING=true`.
- Testing with OpenAI in dev: save a real OpenAI key as the dev learner's key. Run the evaluation set against OpenAI before every release: prompts tuned on Claude don't automatically work as well on OpenAI models.

**Tooling:** `uv`, `ruff`, `pyright` and `pytest` for Python; `eslint`, `prettier` and `vitest` for the frontend.

## 10. Third-party libraries

Rule: use a library when it removes real work and is well maintained; avoid it when it hides something we need control over.

| Library | Where | Purpose |
|---|---|---|
| `fastapi`, `pydantic`, `pydantic-settings` | all Python services | API, LLM output schemas and validation, typed config |
| `sqlalchemy` (async) + `aiosqlite`, `alembic` | backend | Database and migrations (D10) |
| `openai` | backend | The provider client (D5) |
| `httpx` | backend | Client for the sandbox (async, cancellable) |
| `sse-starlette` | backend | The SSE endpoint |
| `argon2-cffi` | backend | Password hashing (D4) |
| `cryptography` | backend | Fernet encryption of the API keys (D2) |
| `quickjs` + `katex.min.js` | backend | The KaTeX check of explanations (stage 2), without a second runtime in the image ([backend.md](backend.md) §10). Same KaTeX version as the frontend's. |
| Caddy | web | HTTPS with automatic certificates, static files, reverse proxy |
| Claude Code CLI | llm-shim (dev, host) | The dev LLM (D6) |
| Manim CE **0.22.x** (image `v0.22.1`), `ffmpeg`, `numpy`, `sympy` | sandbox | Rendering and numerical checks. The version is pinned because the Manim API changes between minor versions, and the helper library, `{{manim_guide}}` in the video prompts and the dev skill (`.claude/skills/manim/`) are all written for 0.22. Upgrading means updating all three and rerunning the evaluation set. |
| Frontend libraries | frontend | See §7 |

Checks that span several objects, such as "this scene's start state equals the previous scene's end state", stay in pipeline code, not in Pydantic models.

## 11. Rejected alternatives

| Alternative | Why not |
|---|---|
| Self-hosted: every learner runs the whole app with their own Claude subscription (the previous design) | Every learner must install Docker and run four containers. Using Claude subscriptions in a tool others install is close to Anthropic's terms on third-party products. |
| Hosted site + a local LLM server on the learner's machine that connects out to the backend | A second program for every learner to install and keep running, plus pairing tokens; and a hosted service running on its users' Claude subscriptions is even closer to those terms. |
| Hosted site + a relay in the learner's browser calling `localhost` | Works only while a tab is open (videos take minutes); answer keys visible in the dev tools; browsers block or ask before public sites call `localhost`. |
| The app owner's API key for everyone | The owner would pay for every learner's usage. |
| The Claude Code CLI in production | A subscription is for the subscriber's own use; it can't serve other people. |
| A Python class that imitates the `openai` SDK for dev | It would copy a large typed interface and break silently on SDK updates; the shim keeps dev and production on the same code path (D6). |
| GitHub Pages / Actions as the server or renderer | Pages serves only static files. Actions is CI: its terms forbid using it as general compute, and every run waits in a queue and starts a fresh machine. |
| A Cloudflare Tunnel | Not needed: the VPS has a public IP. |
| Shared media volume in the sandbox | Code rendered for one learner could read every learner's videos (D8). |
| Docker socket in the backend for per-run containers | Gives the backend root on the host (§4). |
| Redis/Celery job queue | See D9. |
| Postgres | See D10. |
| WebSockets | See D11. |
| Third-party Manim MCP servers | See [video-pipeline.md](video-pipeline.md). |

## 12. Open questions

- ~~Check that a host service bound to `127.0.0.1` is reachable from a container as `host.docker.internal`~~ Verified on Docker Desktop for Windows 2026-12-05 (implementation-plan joint test list). Still unverified on Linux (it needs the `host-gateway` mapping and the shim bound to the Docker bridge address). Only affects dev.
- ~~Pin the fields of the CLI's JSON output~~ Done for CLI 2.1.337 ([llm-shim.md](llm-shim.md) §8); the contract test keeps them true. Still open: the exact output of a logged-out CLI and of a reached usage limit.
- Run the strict-schema contract test against OpenAI for every schema in the pipeline docs.
- Default models in the catalog: decide by measuring on the evaluation set, separately for each tier.
- Default concurrency limits (per learner 4, global 16, renders 1–2): tune on the real VPS.
- Check that the video endpoint supports HTTP Range requests (needed for seeking).

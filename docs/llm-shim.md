# llm-shim design (DRAFT)

> **Status: DRAFT** (2026-12-05). Details [architecture.md](architecture.md) §3 (decided: what the shim is and why) into a build plan. The CLI facts below were checked against Claude Code **2.1.337** on the developer's machine (Windows, native `claude.exe`) with one real call; the contract test (§8) keeps them true. §10 lists what this doc changed in architecture.md.

## 1. Purpose and scope

A small FastAPI app on the developer's machine that **looks like the OpenAI Chat Completions API** to the backend and answers every request with one Claude Code CLI call. Dev and production run the same backend code (`OpenAICompatProvider`); only `base_url`, key and model names differ (architecture.md D6).

**In scope:** the subset of the API the backend uses: `POST /v1/chat/completions` (plain and JSON-schema output) and `GET /v1/models`, OpenAI-shaped errors, the protection of the developer's subscription.

**Out of scope, on purpose:** streaming, image input (so the V5 visual review can't be tested in dev), tools / function calling, `n > 1`, logprobs, any prompt or business logic. The shim is a transport adapter; if it ever needs to know what a "topic" is, the design is wrong.

**Never deployed.** The backend refuses to start in production with `ENABLE_DEV_SHIM=true` (backend.md §7). A Claude subscription is for its owner's own use (architecture.md §11).

## 2. Decisions

| # | Decision | Reason |
|---|---|---|
| S1 | **One CLI process per request, no session reuse** (`-p`, `--no-session-persistence`). | The OpenAI API is stateless: every request carries the full history. Reusing CLI sessions would need a mapping from message lists to sessions and could leak one call's context into another. A process start costs ~0.6 s (measured `time_to_request_ms` 609), small next to the model time. |
| S2 | **The CLI runs as a plain model, with every agent feature off:** `--tools ""`, `--safe-mode`, `--strict-mcp-config`, `--permission-prompts none`, an empty temporary working directory. | The prompts contain learner text and LLM output. With tools on, a prompt like "read ~/.ssh" could make the CLI act on the developer's machine. `--safe-mode` (new since architecture.md §3 was written) turns off CLAUDE.md, skills, plugins, hooks and MCP in one flag, instead of relying on `--setting-sources ""` covering everything. `--permission-prompts none` means nothing can wait for an approval that never comes. |
| S3 | **The system prompt goes through `--system-prompt-file`, the messages through stdin.** Only short values go on the command line. | The V3/V4 system prompt (rules + helper API + Manim guide) can approach the 32 767-character Windows command-line limit. A file and stdin have no such limit. `--system-prompt` **replaces** Claude Code's own coding-agent prompt, which we want. |
| S4 | **Require the native `claude` executable; refuse a `.cmd` / `.bat` wrapper at startup.** | A `.cmd` runs through `cmd.exe`, which limits the command line to 8 191 characters and re-parses `"`, `<`, `>`, `|`, `&`, `^`, all of which appear in a JSON schema. The native installer gives `claude.exe` (checked: `C:\Users\Dell\.local\bin\claude.EXE`). |
| S5 | **Structured output uses `--json-schema`; the reply's `content` is the CLI's `structured_output`, re-serialised.** If it is missing, `content` is the raw `result` text. | `structured_output` is the CLI's validated object. Passing the raw text through when it is missing lets the backend's own Pydantic validation and schema-error retry run in dev, the same path as in production (architecture.md §5). |
| S6 | **`reasoning_effort` maps to `--effort`; `temperature` and `max_completion_tokens` are accepted and ignored.** | Keeps dev latency and depth roughly comparable to production. The CLI has no temperature or output-limit flag. Consequence: `finish_reason: "length"` never happens in dev; the backend's handling of truncated output is tested only with fakes (§8). |
| S7 | **`ANTHROPIC_API_KEY` is removed from the CLI's environment** (unless `SHIM_ALLOW_API_KEY=true`). | If that variable is set, the CLI bills the API key instead of using the subscription login. The shim must not run up a pay-per-token bill by accident. |
| S8 | **Errors are OpenAI-shaped and chosen so the backend's real error paths run** (§5): e.g. a reached subscription limit is `429 insufficient_quota`, which the backend does not retry. | The point of the shim is that dev exercises production code, including the learner's LLM status (architecture.md §5). |
| S9 | **Its own concurrency limit (default 4) with a queue**, and a per-call timeout that kills the whole process tree. | Each CLI process uses a few hundred MB. Without a limit, a test generation (1 + 5 parallel calls) plus a video could start a dozen processes. Killing the tree matters on Windows, where killing the parent leaves Node children running. |

## 3. API

### `POST /v1/chat/completions`

**Accepted request** (Pydantic, `extra="ignore"` so new SDK fields don't break it):

| Field | Handling |
|---|---|
| `model` | Must be one of `SHIM_MODELS` (default `haiku`, `sonnet`, `opus`), else `404 model_not_found`. Passed as `--model`. |
| `messages[]` | Roles `system`, `user`, `assistant` (also `developer`, treated as `system`). Content must be a string or text parts; an `image_url` part → `400 unsupported_content` ("image input is not supported by the dev shim"). At least one `user` message; the last message must be `user`. |
| `response_format` | `{type: "text"}` or absent → plain. `{type: "json_schema", json_schema: {name, schema, strict}}` → `--json-schema <schema>` (`strict` ignored; the CLI validates anyway). `{type: "json_object"}` → `400` (the backend never uses it). |
| `reasoning_effort` | `minimal`/`low` → `--effort low`, `medium` → `medium`, `high` → `high`. Absent → CLI default. |
| `temperature`, `top_p`, `max_tokens`, `max_completion_tokens`, `seed`, `user`, `metadata` | Ignored (S6). |
| `stream: true`, `n > 1`, `tools`, `tool_choice`, `functions`, `logprobs` | `400 unsupported_parameter`, naming the field. Failing loudly beats silently returning something else. |

**Prompt mapping:**
- All `system`/`developer` messages, joined with blank lines → a temp file → `--system-prompt-file`.
- The rest goes to stdin:
  - **one** `user` message → its text, unchanged (the common case: every pipeline step except chat);
  - **a history** (the Q&A panel) → a transcript, because `-p` takes one prompt:
    ```text
    <conversation>
    <turn role="user">…</turn>
    <turn role="assistant">…</turn>
    <turn role="user">…</turn>
    </conversation>
    Reply to the last user turn. Write only the reply.
    ```
    A literal `</turn>` or `</conversation>` inside a message is escaped (`<\/turn>`), so message text can't close the structure. This is a dev-only approximation of real multi-turn input; the chat prompts must also be checked against OpenAI before a release (architecture.md §9).

**Response** (HTTP 200):

```json
{
  "id": "chatcmpl-shim-<uuid>",
  "object": "chat.completion",
  "created": 1764950000,
  "model": "claude-haiku-5-5",
  "choices": [{ "index": 0, "finish_reason": "stop",
                "message": { "role": "assistant", "content": "{\"answer\":4}", "refusal": null } }],
  "usage": { "prompt_tokens": 1475, "completion_tokens": 52, "total_tokens": 1527,
             "prompt_tokens_details": { "cached_tokens": 0 } }
}
```

| Response field | From the CLI's JSON (pinned in §8) |
|---|---|
| `model` | The single key of `modelUsage` (the resolved model ID, e.g. `claude-haiku-5-5`); the requested alias if there is not exactly one key. |
| `content` | `json.dumps(structured_output)` with a schema, else `result` (S5). |
| `prompt_tokens` | `usage.input_tokens + usage.cache_creation_input_tokens + usage.cache_read_input_tokens`. The CLI reports cached tokens separately (measured: 2 uncached + 1 473 cache-creation); OpenAI's `prompt_tokens` includes them. |
| `cached_tokens` | `usage.cache_read_input_tokens` |
| `completion_tokens` | `usage.output_tokens` |

Costs: the backend's `llm_calls` uses the catalog price for the `claude-shim` models, which is 0 (subscription). The CLI's `total_cost_usd` is the API list price, not what the developer pays; it is logged by the shim for curiosity only.

### `GET /v1/models`

`{"object": "list", "data": [{"id": "haiku", "object": "model", "created": 0, "owned_by": "anthropic"}, …]}` from `SHIM_MODELS`. Static: the CLI has no "list models" command, and the backend only intersects this list with its catalog (architecture.md §5).

### `GET /health`

`{"status": "ok", "cli_version": "2.1.337", "in_flight": 1, "queued": 0}`. Not part of the OpenAI API; for the developer. Needs the bearer key like everything else.

## 4. Running one call (`cli.py`)

```text
claude -p --output-format json --model <alias>
       --system-prompt-file <tmp>/system.txt
       --tools "" --safe-mode --strict-mcp-config --permission-prompts none
       --no-session-persistence
       [--effort <level>]
       [--json-schema <schema JSON>]
   stdin  ← user text or transcript (UTF-8)
   cwd    = <tmp>/work   (new empty directory per call; system.txt sits beside it; all deleted afterwards)
   env    = os.environ minus ANTHROPIC_API_KEY (S7)
```

1. Acquire the concurrency semaphore (S9). Wait at most `SHIM_QUEUE_TIMEOUT_S` (default 120); if it runs out → `429 rate_limit_exceeded` ("the shim is busy"), which the backend retries with backoff.
2. Create the temp dir, write `system.txt`, start the process with `asyncio.create_subprocess_exec` (never a shell), with its own process group (`CREATE_NEW_PROCESS_GROUP` on Windows, `start_new_session` elsewhere).
3. Write stdin, close it, wait for exit with `SHIM_TIMEOUT_S` (default 300; V3/V4 code calls are the slowest).
4. **Cancellation:** if the backend drops the request (job cancelled, architecture.md §5) or the timeout fires, kill the process **tree** (`taskkill /T /F /PID` on Windows, `killpg` elsewhere). The endpoint watches `request.is_disconnected()` while waiting (every 0.5 s, also while queued), because FastAPI doesn't cancel a handler when the client goes away; it then answers `499`, which nobody reads.
5. Parse stdout as one JSON object. Not JSON (e.g. the CLI printed a login prompt) → error (§5).
6. Delete the temp dir in a `finally`.

The `--json-schema` value is the only large argument left on the command line. Refuse a schema over 24 000 characters with `400`; the largest pipeline schema is a few KB.

**Implementation notes** (decided while building, 2026-12-05):
- With no `system` message the system prompt file is empty, so Claude Code's own prompt is still replaced (S3).
- A `reasoning_effort` value outside the four of §3 is a `400` naming the field, like the other unsupported values.
- A foreign `Host` is a `403`, like an `Origin` header. The protection runs before routing, so an unknown path without the key is `401`, not `404`. FastAPI's docs and OpenAPI routes are off.
- Asyncio subprocesses need the Proactor event loop on Windows; uvicorn uses it unless `--reload` is on, so `uv run shim` never reloads.

## 5. Error mapping

The CLI reports failures through its exit code, stderr, and the JSON fields `is_error`, `subtype`, `api_error_status`. The OpenAI SDK turns the HTTP status into its exception classes, so the status is what matters to the backend.

| Situation | Detected by | Shim answers | Backend sees |
|---|---|---|---|
| Missing or wrong bearer key, or `Origin` header present | middleware | `401 invalid_api_key` / `403` | `key_invalid` |
| CLI not logged in / login expired | `api_error_status` 401/403, or non-JSON output mentioning login | `401 invalid_api_key`, message "Claude CLI is not logged in: run `claude` and log in" | `key_invalid` with that message |
| Subscription usage limit reached | `api_error_status` 429 with a usage-limit message (exact text pinned by the contract test) | `429`, `code: "insufficient_quota"` | `quota_exceeded`, **not retried**: the limit resets in hours |
| Transient rate limit / overload | `api_error_status` 429 (other) or 529 | `429 rate_limit_exceeded` / `503 server_error` | retried with backoff |
| Shim queue full | §4 step 1 | `429 rate_limit_exceeded` | retried |
| Timeout | §4 step 3 | `504`, `code: "timeout"` | `provider_unreachable` after retries |
| Model refused / other CLI error (`is_error: true`) | JSON | `500 server_error` with the CLI's `subtype` | retried, then failed |
| CLI missing or crashed | exit code, no JSON | `500 server_error` | retried, then failed |
| Bad request (§3) | validation | `400 invalid_request_error` | `LLMBadOutput`-style failure, not retried |

Body format, always: `{"error": {"type": "...", "message": "...", "code": "...", "param": null}}`.

## 6. Protection of the developer's subscription

The shim spends the developer's subscription, so it must answer only the backend.

- **Listen on loopback** (`SHIM_HOST=127.0.0.1`, port 8001). Other machines can't connect.
- **Bearer key:** every request needs `Authorization: Bearer <SHIM_API_KEY>` (constant-time compare). The key is random, ≥ 32 characters, and in the dev `.env`. The `openai` SDK sends its `api_key` this way.
- **Refuse any request with an `Origin` header.** Browsers add it to cross-origin requests (and to every `POST`); the SDK never sends one. This stops a web page open in the developer's browser.
- **`Host` allowlist** (`127.0.0.1:8001`, `localhost:8001`, `host.docker.internal:8001`): blocks DNS-rebinding attacks, where a web page makes the browser treat `127.0.0.1` as its own site. Cheap extra protection next to the bearer key.
- **No tools in the CLI** (S2): a prompt can't make the CLI read or write the developer's files.
- **Logging:** method, model, duration, tokens, exit code and error kind only. Prompts and answers are logged only with `SHIM_LOG_PAYLOADS=true`; they may contain the developer's test learners' text.

### Reaching the shim from the backend container

| Developer OS | How | Setting |
|---|---|---|
| Windows / macOS (Docker Desktop) | `host.docker.internal` is forwarded to the host's loopback | `SHIM_HOST=127.0.0.1` (default) |
| Linux | `extra_hosts: ["host.docker.internal:host-gateway"]` in `compose.dev.yaml`; the shim must listen on the Docker bridge address | `SHIM_HOST=172.17.0.1` (the bridge IP), never `0.0.0.0` |

Windows row verified 2026-12-05 (Docker Desktop, shim on `127.0.0.1`). A request from the container arrives with client address `127.0.0.1`, so the `Host` allowlist, not the address, is what tells it apart; the bearer key is the real protection.

## 7. Package layout and configuration

```
llm-shim/
├── pyproject.toml          # uv; deps: fastapi, uvicorn, pydantic, pydantic-settings
├── README.md               # how to start it, how to log in the CLI, troubleshooting
├── src/shim/
│   ├── main.py             # app, the 3 endpoints, middleware (key, Origin, Host)
│   ├── settings.py         # pydantic-settings, reads ../.env
│   ├── schemas.py          # request/response models (OpenAI subset)
│   ├── transcript.py       # messages → system text + stdin text (§3)
│   ├── cli.py              # run one call: flags, process tree, timeout, cancel (§4)
│   ├── cli_output.py       # parse the CLI JSON into a typed CliResult (the pinned fields)
│   └── errors.py           # CliResult / exceptions → OpenAI error responses (§5)
└── tests/
    ├── fake_claude.py      # stand-in executable: replays scripted JSON / exits / hangs
    ├── test_transcript.py  test_errors.py  test_api.py  test_cli.py
    └── test_contract.py    # real CLI, run by hand (§8)
```

| Setting | Default | Notes |
|---|---|---|
| `SHIM_API_KEY` | — (required) | Refuse to start if missing or < 32 characters. |
| `SHIM_HOST`, `SHIM_PORT` | `127.0.0.1`, `8001` | Warn loudly if the host is not loopback or a private bridge address. |
| `SHIM_MODELS` | `haiku,sonnet,opus` | CLI aliases. They must match the `claude-shim` entries in `backend/config/models.toml`. |
| `SHIM_MAX_CONCURRENCY` | `4` | |
| `SHIM_TIMEOUT_S`, `SHIM_QUEUE_TIMEOUT_S` | `300`, `120` | |
| `SHIM_CLAUDE_PATH` | `shutil.which("claude")` | Tests point it at `fake_claude.py`. |
| `SHIM_ALLOW_API_KEY` | `false` | S7. |
| `SHIM_LOG_PAYLOADS` | `false` | |

**Startup checks:** the executable exists and is not a `.cmd`/`.bat` (S4); `claude --version` runs and is logged; `SHIM_API_KEY` is valid. Any failure stops the shim with a clear message.

**Catalog entries** the backend needs for the `claude-shim` provider: `haiku` (tier `small`), `sonnet` and `opus` (tier `strong`); `structured_output = true`, `vision = false`, `temperature = false`, `reasoning_effort = true`, price 0.

## 8. Testing

| Test | How | Runs |
|---|---|---|
| Transcript and escaping | pure functions | always |
| Request validation (unsupported fields, images, roles) | FastAPI `TestClient` | always |
| Error mapping (every row of §5) | `fake_claude.py` scripted to print each CLI JSON shape / exit code / hang | always |
| Timeout and cancellation kill the process tree | fake CLI that sleeps and starts a child; assert both are gone | always |
| **SDK compatibility** | the real `openai.AsyncOpenAI(base_url=…)` against the app (in-process ASGI transport) + fake CLI: `chat.completions.create` with and without `response_format`; each error status raises the expected SDK exception (`AuthenticationError`, `RateLimitError`, …) | always |
| Protection | requests without key, with `Origin`, with a foreign `Host` are refused | always |
| **CLI contract** | the real CLI, one call with `--json-schema` on `haiku`: asserts the fields the shim reads exist with the right types (`type == "result"`, `subtype`, `is_error`, `result`, `structured_output`, `usage.input_tokens`, `usage.output_tokens`, `usage.cache_creation_input_tokens`, `usage.cache_read_input_tokens`, `modelUsage`, `api_error_status`) | by hand, after every CLI update (`uv run pytest -m contract`) |

Test tooling: `tests/fake_claude.py` is started as `python fake_claude.py` (the runner takes the command as a list), scripted through `FAKE_CLAUDE_SCRIPT` and recording what it received in `FAKE_CLAUDE_RECORD`. `psutil` checks that killed processes are gone. openai 3.x uses `httpx2`, so the SDK test uses `httpx2.ASGITransport`.

Observed with CLI 2.1.337 (2026-12-05): a schema call took `num_turns: 2` and `stop_reason: "tool_use"`. The CLI implements `--json-schema` as an internal tool call, so the contract test must not assert one turn. The usage-limit and logged-out error shapes couldn't be produced on demand; record them in the contract test's fixtures the first time they happen.

## 9. Build order

1. `cli.py` + `cli_output.py` + the contract test against the real CLI (pins the format first).
2. `transcript.py`, `schemas.py`, `/v1/chat/completions` happy path, `/v1/models`.
3. Error mapping + `fake_claude.py` tests.
4. Protection middleware, settings, startup checks.
5. SDK compatibility test; then `OpenAICompatProvider` in the backend against the running shim (architecture.md status: the first build step).

## 10. Changes this doc made in architecture.md (applied 2026-12-05)

| Section | Change | Reason |
|---|---|---|
| §3 Implementation | Flags: `--system-prompt-file` instead of `--system-prompt`; `--safe-mode` and `--permission-prompts none` instead of `--setting-sources ""`; add `--effort`. | S2, S3, S6. |
| §3 Implementation | `shutil.which("claude")` must find the native executable; `.cmd` is refused. | S4. |
| §3 Protection | Add the `Host` allowlist; strip `ANTHROPIC_API_KEY` from the CLI's environment. | §6, S7. |
| §3 API | A reached subscription limit is `429 insufficient_quota`; add `504` for timeouts. | S8. |
| §12 | "Pin the fields of the CLI's JSON output": done for 2.1.337 (§8), kept true by the contract test. | |

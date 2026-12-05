# llm-shim (development only)

An OpenAI-compatible API (`/v1/chat/completions`, `/v1/models`) around the Claude Code CLI, so the backend can run on the developer's Claude subscription with the same code it uses for OpenAI in production. **Never deployed.** Design: [../docs/llm-shim.md](../docs/llm-shim.md).

## Start

1. Install and log in to the Claude Code CLI with the native installer (`claude.exe` on Windows; a `claude.cmd` wrapper is refused).
2. Set `SHIM_API_KEY` in the repo's `.env` (random, at least 32 characters; see `.env.example`).
3. `uv run shim` → checks the CLI (`claude --version`, native executable), then listens on `http://127.0.0.1:8001`. Don't add `--reload` (Windows: no subprocess support then).
4. Check it: `curl -H "Authorization: Bearer $SHIM_API_KEY" -H "Host: 127.0.0.1:8001" http://127.0.0.1:8001/health`.

The dev learner saves the same `SHIM_API_KEY` as their API key in the app's settings, with the provider `claude-shim`.

## Settings

All settings are `SHIM_*` variables (environment or the repo's `.env`): see [llm-shim.md §7](../docs/llm-shim.md).

## Tests

- `uv run pytest`: all tests with a fake CLI (no subscription use).
- `uv run pytest -m contract`: the **real** CLI contract test, by hand after every CLI update.

## Troubleshooting

- *"refuses to start: … SHIM_API_KEY"*: the key is missing or shorter than 32 characters.
- *"refuses to start: … wrapper"*: `claude` on PATH is a `.cmd`/`.bat`; install the native CLI or set `SHIM_CLAUDE_PATH`.
- `401` with "Claude CLI is not logged in": run `claude` once and log in.
- `403`: the request had an `Origin` header or a `Host` outside the allowlist (llm-shim.md §6).
- Linux: the backend container reaches the shim through the Docker bridge; set `SHIM_HOST` to the bridge address (llm-shim.md §6).

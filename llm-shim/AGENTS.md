# llm-shim (development only)

A small FastAPI app on the developer's machine that **looks like the OpenAI Chat Completions API** and answers each request with one Claude Code CLI call, so dev and production run the same backend code. **Never deployed.**

**Detailed plan:** [docs/llm-shim.md](../docs/llm-shim.md), build order §9; overall order: [docs/implementation-plan.md](../docs/implementation-plan.md) step 2. Context: [docs/architecture.md](../docs/architecture.md) §3, D6.

## Read before
| Task | Doc sections |
|---|---|
| Accepted requests, response mapping | llm-shim.md §3 |
| CLI flags, process handling | llm-shim.md §2 (S1–S9), §4 |
| Errors | llm-shim.md §5 |
| Protection | llm-shim.md §6 |
| Settings, layout | llm-shim.md §7 |
| Tests, pinned CLI fields | llm-shim.md §8 |

## Commands
- `uv sync` · `uv run shim` (needs `SHIM_API_KEY` in the repo's `.env`)
- `uv run ruff check . && uv run ruff format --check . && uv run pyright`
- `uv run pytest` (fake CLI) · `uv run pytest -m contract` (real CLI, by hand only)

## Hard rules
- **A transport adapter only:** no prompts, no business logic (llm-shim.md §1).
- One CLI process per request, every agent feature off (`--tools ""`, `--safe-mode`, …), empty temp cwd (S1, S2).
- System prompt via file, messages via stdin; never a shell; refuse a `.cmd`/`.bat` CLI (S3, S4).
- Remove `ANTHROPIC_API_KEY` from the CLI's environment (S7).
- Errors are OpenAI-shaped so the backend's real error paths run (S8, §5).
- Only the backend may call it: loopback, bearer key, no `Origin`, `Host` allowlist (§6).
- Never run the real CLI in automated tests.

## Status
Implemented and tested (implementation-plan step 2; suite, contract test and real calls from the backend container pass). Tests drive `tests/fake_claude.py` via `FAKE_CLAUDE_SCRIPT`; see llm-shim.md §4 "Implementation notes" and §8.

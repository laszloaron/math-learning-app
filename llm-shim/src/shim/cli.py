"""Run one Claude CLI call: flags, process tree, timeout, cancel (docs/llm-shim.md §4).

One process per request (S1), every agent feature off (S2), the system prompt in a file and the
messages on stdin (S3), never a shell, its own process group so the whole tree can be killed
(S9), and an environment without ANTHROPIC_API_KEY (S7).

Windows: asyncio subprocesses need the Proactor event loop. `uv run shim` gets it (uvicorn uses
it unless `--reload` or several workers are on); don't start the shim with `--reload`.
"""

import asyncio
import contextlib
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from collections.abc import AsyncGenerator, Sequence
from dataclasses import dataclass
from pathlib import Path

# Flags of §4 that every call gets (S1, S2).
FIXED_FLAGS: tuple[str, ...] = (
    "--output-format", "json",
    "--tools", "",
    "--safe-mode",
    "--strict-mcp-config",
    "--permission-prompts", "none",
    "--no-session-persistence",
)  # fmt: skip

# S4: a .cmd/.bat wrapper runs through cmd.exe, which re-parses the JSON schema argument.
REFUSED_SUFFIXES = (".cmd", ".bat")

VERSION_TIMEOUT_S = 30


class CliStartError(Exception):
    """The CLI could not be started (missing executable, permission)."""


class CliTimeout(Exception):
    """The call ran longer than SHIM_TIMEOUT_S; the process tree was killed."""


class ShimBusy(Exception):
    """No concurrency slot became free within SHIM_QUEUE_TIMEOUT_S."""


@dataclass(frozen=True)
class CliCall:
    model: str
    system_prompt: str
    stdin_text: str
    json_schema: str | None = None  # serialised schema, already size-checked
    effort: str | None = None  # low | medium | high


@dataclass(frozen=True)
class CliProcessResult:
    exit_code: int
    stdout: str
    stderr: str


def resolve_executable(configured: str | None) -> str:
    """SHIM_CLAUDE_PATH or `claude` on PATH; must be the native executable (S4)."""
    path = configured or shutil.which("claude")
    if not path:
        raise CliStartError("the Claude CLI was not found: install it or set SHIM_CLAUDE_PATH")
    if not Path(path).is_file():
        raise CliStartError(f"SHIM_CLAUDE_PATH does not exist: {path}")
    if Path(path).suffix.lower() in REFUSED_SUFFIXES:
        raise CliStartError(
            f"{path} is a {Path(path).suffix} wrapper; use the native installer's claude "
            "executable (llm-shim.md S4)"
        )
    return path


def cli_environment(allow_api_key: bool) -> dict[str, str]:
    env = dict(os.environ)
    if not allow_api_key:
        env.pop("ANTHROPIC_API_KEY", None)  # S7: never bill an API key by accident
    return env


def build_args(call: CliCall, system_prompt_file: Path) -> list[str]:
    args = ["-p", *FIXED_FLAGS, "--model", call.model]
    args += ["--system-prompt-file", str(system_prompt_file)]
    if call.effort is not None:
        args += ["--effort", call.effort]
    if call.json_schema is not None:
        args += ["--json-schema", call.json_schema]
    return args


async def _start(argv: list[str], cwd: Path, env: dict[str, str]) -> asyncio.subprocess.Process:
    """Start without a shell, in its own process group (§4 step 2)."""
    pipe = asyncio.subprocess.PIPE
    if sys.platform == "win32":
        return await asyncio.create_subprocess_exec(
            *argv, stdin=pipe, stdout=pipe, stderr=pipe, cwd=cwd, env=env,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )  # fmt: skip
    return await asyncio.create_subprocess_exec(
        *argv, stdin=pipe, stdout=pipe, stderr=pipe, cwd=cwd, env=env, start_new_session=True
    )


async def kill_tree(proc: asyncio.subprocess.Process) -> None:
    """Kill the process and all its children (S9). On Windows killing only the parent leaves
    the CLI's Node children running."""
    if proc.returncode is not None:
        return
    if sys.platform == "win32":
        with contextlib.suppress(OSError):
            killer = await asyncio.create_subprocess_exec(
                "taskkill", "/T", "/F", "/PID", str(proc.pid),
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
            )  # fmt: skip
            await killer.wait()
    else:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
    with contextlib.suppress(ProcessLookupError):
        proc.kill()
    await proc.wait()


class CliRunner:
    """Starts one CLI process per call. `command` is the executable (and, in tests, the
    interpreter + fake script) without the call's arguments."""

    def __init__(self, command: Sequence[str], *, timeout_s: float, allow_api_key: bool) -> None:
        self.command = list(command)
        self.timeout_s = timeout_s
        self.allow_api_key = allow_api_key

    async def run(self, call: CliCall) -> CliProcessResult:
        tmp = Path(tempfile.mkdtemp(prefix="llm-shim-"))
        try:
            system_file = tmp / "system.txt"
            system_file.write_text(call.system_prompt, encoding="utf-8")
            workdir = tmp / "work"  # empty cwd: nothing for the model to find (S2)
            workdir.mkdir()
            return await self._run_process(build_args(call, system_file), call.stdin_text, workdir)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    async def version(self) -> str:
        result = await self._run_process(["--version"], "", Path(tempfile.gettempdir()))
        if result.exit_code != 0:
            raise CliStartError(f"`claude --version` failed with exit code {result.exit_code}")
        return result.stdout.strip().split()[0] if result.stdout.strip() else "unknown"

    async def _run_process(self, args: list[str], stdin_text: str, cwd: Path) -> CliProcessResult:
        try:
            proc = await _start([*self.command, *args], cwd, cli_environment(self.allow_api_key))
        except OSError as exc:
            raise CliStartError(f"could not start the Claude CLI: {exc}") from None

        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(stdin_text.encode("utf-8")), timeout=self.timeout_s
            )
        except TimeoutError:
            await asyncio.shield(kill_tree(proc))
            raise CliTimeout(f"the Claude CLI did not answer within {self.timeout_s:g} s") from None
        except BaseException:
            # Cancelled (the backend dropped the request) or anything else: no orphans.
            await asyncio.shield(kill_tree(proc))
            raise
        return CliProcessResult(
            exit_code=proc.returncode if proc.returncode is not None else -1,
            stdout=stdout.decode("utf-8", errors="replace"),
            stderr=stderr.decode("utf-8", errors="replace"),
        )


class CallLimiter:
    """The shim's own concurrency limit with a bounded wait (S9, §4 step 1)."""

    def __init__(self, max_concurrency: int, queue_timeout_s: float) -> None:
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self.queue_timeout_s = queue_timeout_s
        self.in_flight = 0
        self.queued = 0

    @contextlib.asynccontextmanager
    async def slot(self) -> AsyncGenerator[None]:
        self.queued += 1
        try:
            await asyncio.wait_for(self._semaphore.acquire(), timeout=self.queue_timeout_s)
        except TimeoutError:
            raise ShimBusy("the shim is busy; try again") from None
        finally:
            self.queued -= 1
        self.in_flight += 1
        try:
            yield
        finally:
            self.in_flight -= 1
            self._semaphore.release()

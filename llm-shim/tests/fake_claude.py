"""Stand-in for the Claude CLI (docs/llm-shim.md §8). Started as `python fake_claude.py <args>`.

Behaviour comes from the FAKE_CLAUDE_SCRIPT environment variable (JSON), all keys optional:
  stdout       object -> printed as JSON; string -> printed raw. Default: an echo result.
  stderr       text for stderr
  exit         exit code (default 0)
  sleep        seconds to sleep before answering (to test timeouts and cancellation)
  spawn_child  start a sleeping child process first (to test that the whole tree is killed)

If FAKE_CLAUDE_RECORD names a file, the invocation is written there as JSON before sleeping:
argv, stdin, system prompt, cwd and its contents, whether ANTHROPIC_API_KEY was set, pids.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


def _flag(args: list[str], name: str) -> str | None:
    return args[args.index(name) + 1] if name in args else None


def default_result(args: list[str], stdin: str) -> dict[str, Any]:
    model = _flag(args, "--model") or "unknown"
    result: dict[str, Any] = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "result": f"echo: {stdin}",
        "num_turns": 1,
        "usage": {
            "input_tokens": 2,
            "output_tokens": 52,
            "cache_creation_input_tokens": 1473,
            "cache_read_input_tokens": 0,
        },
        "modelUsage": {f"claude-{model}-test": {"inputTokens": 2, "outputTokens": 52}},
        "total_cost_usd": 0.0123,
    }
    if "--json-schema" in args:
        result["structured_output"] = {"echo": stdin}
    return result


def main() -> int:
    args = sys.argv[1:]
    if args == ["--version"]:
        print("2.1.337 (Claude Code)")
        return 0

    stdin = sys.stdin.buffer.read().decode("utf-8")
    script: dict[str, Any] = json.loads(os.environ.get("FAKE_CLAUDE_SCRIPT") or "{}")
    system_file = _flag(args, "--system-prompt-file")

    record: dict[str, Any] = {
        "argv": args,
        "stdin": stdin,
        "system": Path(system_file).read_text(encoding="utf-8") if system_file else None,
        "system_file": system_file,
        "cwd": os.getcwd(),
        "cwd_contents": sorted(os.listdir(os.getcwd())),
        "anthropic_api_key_set": "ANTHROPIC_API_KEY" in os.environ,
        "pid": os.getpid(),
    }
    if script.get("spawn_child"):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        record["child_pid"] = child.pid
    if record_path := os.environ.get("FAKE_CLAUDE_RECORD"):
        Path(record_path).write_text(json.dumps(record), encoding="utf-8")

    time.sleep(float(script.get("sleep", 0)))

    out = script.get("stdout", default_result(args, stdin))
    text = out if isinstance(out, str) else json.dumps(out)
    sys.stdout.buffer.write(text.encode("utf-8"))  # UTF-8 like the real CLI, not the locale
    sys.stderr.buffer.write(str(script.get("stderr", "")).encode("utf-8"))
    return int(script.get("exit", 0))


if __name__ == "__main__":
    sys.exit(main())

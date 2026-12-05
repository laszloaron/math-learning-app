"""messages -> system text + stdin text (docs/llm-shim.md §3, "Prompt mapping").

- All system/developer messages, joined with blank lines, become the system prompt (a file).
- One user message goes to stdin unchanged (every pipeline step except chat).
- A history (the Q&A panel) becomes a transcript, because `-p` takes one prompt. A literal
  `</turn>` or `</conversation>` inside a message is escaped, so message text can't close the
  structure. Dev-only approximation of real multi-turn input.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

Role = Literal["system", "user", "assistant"]

_CLOSING_TAG = re.compile(r"</(turn|conversation)>", re.IGNORECASE)

TRANSCRIPT_INSTRUCTION = "Reply to the last user turn. Write only the reply."


@dataclass(frozen=True)
class CliPrompt:
    system: str
    stdin: str


def escape(text: str) -> str:
    return _CLOSING_TAG.sub(lambda m: f"<\\/{m.group(1)}>", text)


def build_prompt(messages: Sequence[tuple[Role, str]]) -> CliPrompt:
    system = "\n\n".join(text for role, text in messages if role == "system")
    turns = [(role, text) for role, text in messages if role != "system"]
    if len(turns) == 1:
        return CliPrompt(system=system, stdin=turns[0][1])
    lines = ["<conversation>"]
    lines += [f'<turn role="{role}">{escape(text)}</turn>' for role, text in turns]
    lines += ["</conversation>", TRANSCRIPT_INSTRUCTION]
    return CliPrompt(system=system, stdin="\n".join(lines))

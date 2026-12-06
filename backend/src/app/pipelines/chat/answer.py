"""`ChatAnswerer`: one answer from the learner-selected model (docs/backend.md §6.5)."""

from app.llm.errors import LLMBadOutput
from app.llm.types import LLM
from app.pipelines.chat.history import ChatHistoryBuilder, ChatInput


class ChatAnswerer:
    def __init__(self, history: ChatHistoryBuilder) -> None:
        self.history = history

    async def answer(self, llm: LLM, data: ChatInput) -> str:
        text = (await llm.generate(self.history.build(data))).strip()
        if not text:
            raise LLMBadOutput("The model returned an empty answer.")
        return text

"""`ChatHistoryBuilder` (docs/architecture.md §5 "Conversations"): the backend owns the
conversation. For every new question the prompt is built from the database: the system prompt,
the topic's lesson, then the stored visible question/answer pairs, then the new question.
Concept checks are never sent back as history.

The lesson goes into the first user message (data in the user message, the fixed rules in the
system message: explanation-pipeline.md §9), so the system message stays cacheable.
"""

from pydantic import BaseModel

from app.llm.types import Message, Prompt
from app.prompts.library import PromptLibrary


class Exchange(BaseModel):
    question: str
    answer: str


class ChatInput(BaseModel):
    title: str
    explanation_md: str
    history: list[Exchange]
    question: str
    existing_titles: list[str]
    exclude_keys: list[str]


class ChatHistoryBuilder:
    def __init__(self, prompts: PromptLibrary) -> None:
        self.prompts = prompts

    def build(self, data: ChatInput) -> Prompt:
        questions = [e.question for e in data.history] + [data.question]
        first = self.prompts.render(
            "chat",
            "answer",
            title=data.title,
            explanation_md=data.explanation_md,
            question=questions[0],
        )
        messages = list(first.messages)
        for exchange, next_question in zip(data.history, questions[1:], strict=True):
            messages.append(Message(role="assistant", content=exchange.answer))
            messages.append(
                Message(
                    role="user",
                    content=self.prompts.text("chat", "question", question=next_question),
                )
            )
        return Prompt(system=first.system, messages=messages, version=first.version)

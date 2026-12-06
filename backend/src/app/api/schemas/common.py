"""Shared schema pieces (docs/backend.md §6.7): request size limits. Every text a learner sends
ends up in a paid LLM call on their key, so every one has a maximum length."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

MAX_PROMPT = 4000
MAX_TOPIC = 200
MAX_MODEL_ID = 200

Prompt = Annotated[str, Field(max_length=MAX_PROMPT)]
ModelId = Annotated[str, Field(min_length=1, max_length=MAX_MODEL_ID)]


class Request(BaseModel):
    """Requests reject unknown fields, so a typo in a client is an error, not ignored."""

    model_config = ConfigDict(extra="forbid")


class IdTitle(BaseModel):
    id: int
    title: str

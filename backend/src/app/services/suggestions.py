"""`SuggestionService` (docs/backend.md §3.9, §6.6; US-08).

- A new learner (no topics) gets 3-5 starter topics from the config; no LLM call.
- Otherwise one small LLM call (`topics.suggest`) on the 20 newest titles. The result is cached
  in memory, keyed by user ID and a hash of those titles, so it is recomputed only when the
  history changes. Losing the cache on restart costs one call.
- Suggestions the learner already has (same `match_key`) are dropped.
- Suggestions are optional (a *Should* story): when the LLM call fails, the starter topics are
  returned instead of an error, so the new-topic page never breaks because of them. The failure
  still reaches the LLM status through `StepLLM`.
"""

import hashlib
import json
import logging
import random

from pydantic import BaseModel, Field, field_validator

from app.db.uow import UnitOfWorkFactory
from app.domain.titles import match_key
from app.llm.errors import LLMError
from app.llm.factory import LLMFactory
from app.llm.schema import register
from app.prompts.library import PromptLibrary

log = logging.getLogger(__name__)

RECENT = 20
MIN_SUGGESTIONS, MAX_SUGGESTIONS = 3, 5
CACHE_SIZE = 1000


@register
class TopicSuggestions(BaseModel):
    topics: list[str] = Field(json_schema_extra={"maxItems": MAX_SUGGESTIONS})

    @field_validator("topics")
    @classmethod
    def _bounds(cls, value: list[str]) -> list[str]:
        if len(value) > MAX_SUGGESTIONS:
            raise ValueError(f"at most {MAX_SUGGESTIONS} topics")
        return value


def history_hash(titles: list[str]) -> str:
    return hashlib.sha256(json.dumps(titles).encode("utf-8")).hexdigest()


class SuggestionService:
    def __init__(
        self,
        *,
        uow: UnitOfWorkFactory,
        factory: LLMFactory,
        prompts: PromptLibrary,
        starter_topics: list[str],
        rng: random.Random | None = None,
    ) -> None:
        self.uow = uow
        self.factory = factory
        self.prompts = prompts
        self.starters = starter_topics
        self.rng = rng or random.Random()
        self._cache: dict[int, tuple[str, list[str]]] = {}

    def forget(self, user_id: int) -> None:
        self._cache.pop(user_id, None)

    async def suggest(self, user_id: int) -> list[str]:
        async with self.uow.read() as uow:
            recent = await uow.topics.recent_titles(user_id, RECENT)
            existing = await uow.topics.match_keys(user_id)
        if not recent:
            return self._starters(existing)
        key = history_hash(recent)
        cached = self._cache.get(user_id)
        if cached is not None and cached[0] == key:
            return cached[1]
        try:
            llm = await self.factory.for_step(user_id, "topics.suggest")
            prompt = self.prompts.render(
                "topics", "suggest", recent_topics="\n".join(f"- {t}" for t in recent)
            )
            result = await llm.generate_structured(prompt, TopicSuggestions)
        except LLMError as exc:
            log.info("suggestions fell back to the starter topics: %s", exc.kind)
            return self._starters(existing)
        topics = self._clean(result.topics, existing)
        if len(topics) < MIN_SUGGESTIONS:
            topics += [t for t in self._starters(existing | {match_key(x) for x in topics})]
            topics = topics[:MAX_SUGGESTIONS]
        if len(self._cache) >= CACHE_SIZE:
            self._cache.pop(next(iter(self._cache)))
        self._cache[user_id] = (key, topics)
        return topics

    @staticmethod
    def _clean(titles: list[str], existing: set[str]) -> list[str]:
        seen = set(existing)
        out: list[str] = []
        for title in titles:
            title = " ".join(title.split())
            key = match_key(title)
            if not title or key in seen:
                continue
            seen.add(key)
            out.append(title)
        return out[:MAX_SUGGESTIONS]

    def _starters(self, existing: set[str]) -> list[str]:
        pool = [t for t in self.starters if match_key(t) not in existing]
        return self.rng.sample(pool, min(MAX_SUGGESTIONS, len(pool)))

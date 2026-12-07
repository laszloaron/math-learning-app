"""The model catalog (`config/models.toml`, docs/architecture.md §5).

A model dropdown shows the catalog models that the learner's key can use: the models of the
key's provider ∩ the key's `GET /v1/models`.
"""

import math
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

Tier = Literal["small", "strong"]


@dataclass(frozen=True)
class ProviderConfig:
    id: str
    base_url: str
    dev_only: bool = False
    label: str = ""  # shown in the settings' provider choice; the id when empty


@dataclass(frozen=True)
class ModelInfo:
    id: str
    provider: str
    label: str
    tier: Tier
    structured_output: bool
    vision: bool
    temperature: bool
    reasoning_effort: bool
    reasoning_allowance: int = 0
    recommended_for: tuple[str, ...] = field(default_factory=tuple)
    input_price: float | None = None  # USD per million tokens; None = unknown
    output_price: float | None = None

    def cost_usd(self, input_tokens: int | None, output_tokens: int | None) -> float | None:
        if self.input_price is None or self.output_price is None:
            return None
        if input_tokens is None or output_tokens is None:
            return None
        return (input_tokens * self.input_price + output_tokens * self.output_price) / 1_000_000


class ModelCatalog:
    def __init__(self, providers: dict[str, ProviderConfig], models: list[ModelInfo]) -> None:
        self.providers = providers
        self.models = models

    @classmethod
    def load(cls, path: Path, *, shim_base_url: str, enable_dev_shim: bool) -> "ModelCatalog":
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        providers: dict[str, ProviderConfig] = {}
        for pid, raw in data.get("providers", {}).items():
            dev_only = bool(raw.get("dev_only", False))
            if dev_only and not enable_dev_shim:
                continue  # the dev shim exists only with ENABLE_DEV_SHIM (architecture.md §5)
            base_url = str(raw["base_url"])
            if base_url == "settings:claude_shim_base_url":
                base_url = shim_base_url
            providers[pid] = ProviderConfig(pid, base_url, dev_only, str(raw.get("label", pid)))
        models = [
            ModelInfo(
                id=str(m["id"]),
                provider=str(m["provider"]),
                label=str(m["label"]),
                tier=m["tier"],
                structured_output=bool(m["structured_output"]),
                vision=bool(m["vision"]),
                temperature=bool(m["temperature"]),
                reasoning_effort=bool(m["reasoning_effort"]),
                reasoning_allowance=int(m.get("reasoning_allowance", 0)),
                recommended_for=tuple(m.get("recommended_for", [])),
                input_price=m.get("input_price"),
                output_price=m.get("output_price"),
            )
            for m in data.get("models", [])
            if m["provider"] in providers
        ]
        return cls(providers, models)

    def provider(self, provider_id: str) -> ProviderConfig | None:
        return self.providers.get(provider_id)

    def get(self, provider_id: str, model_id: str) -> ModelInfo | None:
        return next(
            (m for m in self.models if m.provider == provider_id and m.id == model_id), None
        )

    def for_provider(self, provider_id: str) -> list[ModelInfo]:
        return [m for m in self.models if m.provider == provider_id]

    def available(self, provider_id: str, key_model_ids: set[str]) -> list[ModelInfo]:
        return [m for m in self.for_provider(provider_id) if m.id in key_model_ids]

    def default_for(
        self, provider_id: str, tier: Tier, among: list[ModelInfo] | None = None
    ) -> ModelInfo | None:
        """The cheapest model of the tier (the initial helper defaults, architecture.md §5);
        a model without a price sorts last, catalog order breaks ties."""
        candidates = [m for m in (among or self.for_provider(provider_id)) if m.tier == tier]
        if not candidates:
            candidates = among or self.for_provider(provider_id)
        if not candidates:
            return None

        def price(m: ModelInfo) -> float:
            if m.input_price is None or m.output_price is None:
                return math.inf
            return m.input_price + m.output_price

        return min(candidates, key=price)

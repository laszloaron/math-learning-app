"""Auth, account, models and LLM status schemas (architecture.md §6; backend.md §3.0)."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field

from app.api.schemas.common import ModelId, Request
from app.db.models import User
from app.domain.enums import LLMStatus
from app.llm.catalog import ModelInfo
from app.services.account import KeyInfo, SettingsView
from app.services.models import Available

Password = Annotated[str, Field(min_length=1, max_length=256)]
Username = Annotated[str, Field(min_length=1, max_length=64)]


class RegisterIn(Request):
    invite_code: Annotated[str, Field(min_length=1, max_length=128)]
    username: Username
    password: Password


class LoginIn(Request):
    username: Username
    password: Password


class MeOut(BaseModel):
    id: int
    username: str

    @classmethod
    def of(cls, user: User) -> "MeOut":
        return cls(id=user.id, username=user.username)


class InviteCheckOut(BaseModel):
    valid: bool


class ApiKeyIn(Request):
    provider: Annotated[str, Field(min_length=1, max_length=64)]
    key: Annotated[str, Field(min_length=1, max_length=512)]


class KeyOut(BaseModel):
    """Never the key itself: the provider and the last 4 characters (B13)."""

    provider: str
    last4: str
    verified_at: datetime

    @classmethod
    def of(cls, key: KeyInfo) -> "KeyOut":
        return cls(provider=key.provider, last4=key.last4, verified_at=key.verified_at)


class ProviderOut(BaseModel):
    id: str
    label: str


class SettingsOut(BaseModel):
    small_tasks_model: str | None
    checking_model: str | None
    small_tasks_default: str | None
    checking_default: str | None
    last_models: dict[str, str]
    key: KeyOut | None
    providers: list[ProviderOut]  # the providers a key can be saved for (US-43)

    @classmethod
    def of(cls, view: SettingsView) -> "SettingsOut":
        return cls(
            small_tasks_model=view.small_tasks_model,
            checking_model=view.checking_model,
            small_tasks_default=view.small_tasks_default,
            checking_default=view.checking_default,
            last_models=view.last_models,
            key=KeyOut.of(view.key) if view.key else None,
            providers=[ProviderOut(id=pid, label=label) for pid, label in view.providers],
        )


class SettingsIn(Request):
    """Null = use the catalog default."""

    small_tasks_model: ModelId | None = None
    checking_model: ModelId | None = None


class DeleteAccountIn(Request):
    password: Password


class ModelOut(BaseModel):
    id: str
    label: str
    tier: str
    recommended_for: list[str]
    input_price: float | None
    output_price: float | None

    @classmethod
    def of(cls, info: ModelInfo) -> "ModelOut":
        return cls(
            id=info.id,
            label=info.label,
            tier=str(info.tier),
            recommended_for=list(info.recommended_for),
            input_price=info.input_price,
            output_price=info.output_price,
        )


class ModelsOut(BaseModel):
    """The catalog models the learner's key can use; the client groups them by `tier`."""

    provider: str
    models: list[ModelOut]
    small_default: str | None
    checking_default: str | None

    @classmethod
    def of(cls, available: Available) -> "ModelsOut":
        return cls(
            provider=available.provider,
            models=[ModelOut.of(m) for m in available.models],
            small_default=available.small_default.id if available.small_default else None,
            checking_default=available.checking_default.id if available.checking_default else None,
        )


class LLMStatusOut(BaseModel):
    status: LLMStatus

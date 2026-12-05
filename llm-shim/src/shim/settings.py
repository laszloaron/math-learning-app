"""Shim settings (docs/llm-shim.md §7). Read from the environment and the project's `.env`
(the repo root, one level above `llm-shim/`)."""

from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"

MIN_KEY_LENGTH = 32


class ShimSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SHIM_", env_file=ROOT_ENV, extra="ignore")

    # Required: the bearer key the backend sends (llm-shim.md §6).
    api_key: SecretStr
    host: str = "127.0.0.1"
    port: int = 8001
    # CLI aliases; must match the claude-shim entries of backend/config/models.toml.
    models: Annotated[list[str], NoDecode] = Field(default=["haiku", "sonnet", "opus"])
    max_concurrency: int = 4
    timeout_s: float = 300
    queue_timeout_s: float = 120
    # Default: shutil.which("claude"), resolved in the startup checks (llm-shim.md S4).
    claude_path: str | None = None
    allow_api_key: bool = False  # S7: keep ANTHROPIC_API_KEY for the CLI
    log_payloads: bool = False

    @field_validator("api_key")
    @classmethod
    def _key_long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < MIN_KEY_LENGTH:
            raise ValueError(f"SHIM_API_KEY must be at least {MIN_KEY_LENGTH} characters")
        return value

    @field_validator("models", mode="before")
    @classmethod
    def _split_models(cls, value: object) -> object:
        if isinstance(value, str):
            return [m.strip() for m in value.split(",") if m.strip()]
        return value

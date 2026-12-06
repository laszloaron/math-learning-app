"""Typed settings from the environment / `.env` (docs/backend.md §7 step 1).

`APP_ENV` is the one setting that says which environment the backend runs in. It defaults to
`production`, so a forgotten setting gives the safe behaviour (docs/architecture.md §9).
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class StartupRefused(RuntimeError):
    """The settings are not allowed in this environment; the backend must not start."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["production", "development"] = "production"

    # Secrets (backend.md B13): Fernet key for the learners' API keys.
    app_encryption_key: SecretStr | None = None

    # Dev-only switches; refused in production (below).
    enable_dev_shim: bool = False
    llm_log_payloads: bool = False
    claude_shim_base_url: str = "http://host.docker.internal:8001/v1"

    # Paths (docs/architecture.md §2, volumes).
    data_dir: Path = Path("/data")
    media_dir: Path = Path("/media")
    models_catalog: Path = Path(__file__).resolve().parents[2] / "config" / "models.toml"

    # Services.
    sandbox_url: str = "http://sandbox:8000"

    # Limits (docs/architecture.md §5; tune on the real VPS, §12).
    llm_per_learner_concurrency: int = 4
    llm_global_concurrency: int = 16

    # Accounts (backend.md §3.0): sliding session expiry.
    session_days: int = 30

    # US-08: suggested to a learner with no topics yet (backend.md §3.9).
    starter_topics: list[str] = [
        "Dot Product",
        "Gradient",
        "Eigenvalues and Eigenvectors",
        "Singular Value Decomposition (SVD)",
        "Softmax Function",
        "Kullback-Leibler Divergence (KL Divergence)",
        "Chain Rule",
        "Bayes' Theorem",
        "Matrix Multiplication",
        "Gradient Descent",
    ]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def database_url(self) -> str:
        return f"sqlite+aiosqlite:///{(self.data_dir / 'app.db').as_posix()}"

    @property
    def session_cookie_secure(self) -> bool:
        # backend.md §3.0: Secure is off only in development (http://localhost).
        return self.is_production


def refuse_unsafe_production(settings: Settings) -> None:
    """backend.md §7 step 1: refuse to start in production with unsafe settings.

    Deliberately not a pydantic validator: pydantic wraps a validator's error in a
    ValidationError that prints the raw input, which includes APP_ENCRYPTION_KEY (B13).
    The message here names the problems only, never a value.
    """
    if not settings.is_production:
        return
    problems: list[str] = []
    key = settings.app_encryption_key
    if key is None or not key.get_secret_value():
        problems.append("APP_ENCRYPTION_KEY is missing")
    if settings.llm_log_payloads:
        problems.append("LLM_LOG_PAYLOADS=true is not allowed in production")
    if settings.enable_dev_shim:
        problems.append("ENABLE_DEV_SHIM=true is not allowed in production")
    if problems:
        raise StartupRefused("Refusing to start (APP_ENV=production): " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()

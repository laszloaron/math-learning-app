"""backend.md §7 step 1: refuse to start in production with unsafe settings."""

import pytest
from pydantic import ValidationError

from app.config import Settings

KEY = "x" * 44


@pytest.fixture(autouse=True)
def _no_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # Make the tests independent of a local .env and the shell.
    for name in ("APP_ENV", "APP_ENCRYPTION_KEY", "ENABLE_DEV_SHIM", "LLM_LOG_PAYLOADS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setitem(Settings.model_config, "env_file", None)


def test_default_environment_is_production() -> None:
    assert Settings(app_encryption_key=KEY).is_production  # pyright: ignore[reportArgumentType]


@pytest.mark.parametrize(
    "overrides",
    [
        {},  # no encryption key
        {"app_encryption_key": KEY, "enable_dev_shim": True},
        {"app_encryption_key": KEY, "llm_log_payloads": True},
    ],
)
def test_production_refuses_unsafe_settings(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError, match="Refusing to start"):
        Settings(app_env="production", **overrides)  # pyright: ignore[reportArgumentType]


def test_development_allows_dev_switches() -> None:
    settings = Settings(app_env="development", enable_dev_shim=True, llm_log_payloads=True)
    assert not settings.is_production
    assert not settings.session_cookie_secure

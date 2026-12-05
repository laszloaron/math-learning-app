"""backend.md §7 step 1: refuse to start in production with unsafe settings."""

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, StartupRefused, refuse_unsafe_production
from app.main import create_app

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
        {"app_encryption_key": ""},  # empty, as in a copied .env.example
        {"app_encryption_key": KEY, "enable_dev_shim": True},
        {"app_encryption_key": KEY, "llm_log_payloads": True},
    ],
)
def test_production_refuses_unsafe_settings(overrides: dict[str, object]) -> None:
    settings = Settings(app_env="production", **overrides)  # pyright: ignore[reportArgumentType]
    with pytest.raises(StartupRefused, match="Refusing to start"):
        refuse_unsafe_production(settings)


def test_refusal_never_contains_the_key() -> None:
    # B13: the message names problems only. A pydantic validator would print the raw input.
    settings = Settings(app_env="production", app_encryption_key=KEY, enable_dev_shim=True)  # pyright: ignore[reportArgumentType]
    with pytest.raises(StartupRefused) as excinfo:
        refuse_unsafe_production(settings)
    assert KEY not in str(excinfo.value)


def test_app_does_not_start_with_unsafe_settings() -> None:
    app = create_app(Settings(app_env="production"))
    with pytest.raises(StartupRefused), TestClient(app):
        pass


def test_development_allows_dev_switches() -> None:
    settings = Settings(app_env="development", enable_dev_shim=True, llm_log_payloads=True)
    refuse_unsafe_production(settings)
    assert not settings.is_production
    assert not settings.session_cookie_secure

"""llm-shim.md §7: refuse to start without a valid SHIM_API_KEY."""

import pytest

from shim.main import load_settings
from shim.settings import ShimSettings


@pytest.fixture(autouse=True)
def _no_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SHIM_API_KEY", raising=False)
    monkeypatch.delenv("SHIM_MODELS", raising=False)
    monkeypatch.setitem(ShimSettings.model_config, "env_file", None)


def test_refuses_without_key() -> None:
    with pytest.raises(SystemExit, match="refuses to start"):
        load_settings()


def test_refuses_short_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHIM_API_KEY", "short")
    with pytest.raises(SystemExit, match="at least 32"):
        load_settings()


def test_defaults_with_valid_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHIM_API_KEY", "k" * 32)
    settings = load_settings()
    assert settings.host == "127.0.0.1"
    assert settings.port == 8001
    assert settings.models == ["haiku", "sonnet", "opus"]


def test_models_from_comma_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHIM_API_KEY", "k" * 32)
    monkeypatch.setenv("SHIM_MODELS", "haiku, sonnet")
    assert load_settings().models == ["haiku", "sonnet"]

"""Protection of the developer's subscription and startup checks (llm-shim.md §6, §7)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import BASE_URL, KEY, auth_headers, chat_body, make_app, make_settings
from shim.main import host_warning, startup_checks


@pytest.fixture
def anonymous() -> TestClient:
    return TestClient(make_app(), base_url=BASE_URL)


@pytest.mark.parametrize("path", ["/v1/models", "/health", "/v1/does-not-exist"])
def test_missing_key_is_401_everywhere(anonymous: TestClient, path: str) -> None:
    response = anonymous.get(path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_api_key"


@pytest.mark.parametrize(
    "authorization",
    ["Bearer wrong-key-" + "x" * 32, f"Basic {KEY}", KEY, f"Bearer {KEY}x", "Bearer "],
)
def test_wrong_key_is_401(anonymous: TestClient, authorization: str) -> None:
    response = anonymous.get("/v1/models", headers={"Authorization": authorization})
    assert response.status_code == 401


def test_key_scheme_is_case_insensitive(anonymous: TestClient) -> None:
    response = anonymous.get("/v1/models", headers={"Authorization": f"bearer {KEY}"})
    assert response.status_code == 200


def test_origin_header_is_refused_even_with_the_key(anonymous: TestClient) -> None:
    response = anonymous.post(
        "/v1/chat/completions",
        json=chat_body(),
        headers={**auth_headers(), "Origin": "http://localhost:5173"},
    )
    assert response.status_code == 403


@pytest.mark.parametrize("host", ["evil.example:8001", "127.0.0.1:9999", "127.0.0.1", ""])
def test_foreign_host_is_refused(anonymous: TestClient, host: str) -> None:
    response = anonymous.get("/v1/models", headers={**auth_headers(), "Host": host})
    assert response.status_code == 403


@pytest.mark.parametrize("host", ["127.0.0.1:8001", "localhost:8001", "host.docker.internal:8001"])
def test_allowed_hosts(anonymous: TestClient, host: str) -> None:
    response = anonymous.get("/v1/models", headers={**auth_headers(), "Host": host})
    assert response.status_code == 200


def test_bridge_host_is_allowed_when_configured() -> None:
    app = make_app(make_settings(host="172.17.0.1"))
    client = TestClient(app, base_url="http://172.17.0.1:8001", headers=auth_headers())
    assert client.get("/v1/models").status_code == 200


# --- startup checks (§7) -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("host", "warns"),
    [
        ("127.0.0.1", False),
        ("localhost", False),
        ("172.17.0.1", False),
        ("0.0.0.0", True),
        ("8.8.8.8", True),
        ("my-laptop", True),
    ],
)
def test_host_warning(host: str, warns: bool) -> None:
    assert (host_warning(host) is not None) is warns


def test_startup_refuses_a_cmd_wrapper(tmp_path: Path) -> None:
    wrapper = tmp_path / "claude.cmd"
    wrapper.write_text("@echo off\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="refuses to start"):
        startup_checks(make_settings(claude_path=str(wrapper)))


def test_startup_refuses_a_missing_cli(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="refuses to start"):
        startup_checks(make_settings(claude_path=str(tmp_path / "claude.exe")))

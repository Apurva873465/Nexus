"""Tests for the provider and chat HTTP API."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from core.llm.manager import ProviderManager
from core.llm.registry import default_settings
from nexus_backend.config_manager import Settings
from nexus_backend.main import create_app


@pytest.fixture
def client(tmp_path, mock_api, make_transport):
    (tmp_path / "database").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    settings = Settings(
        nexus_root=str(tmp_path),
        nexus_db_path=str(tmp_path / "database" / "nexus.sqlite3"),
        _env_file=None,
    )
    app = create_app(settings)
    # Replace the real manager with one backed by the mock HTTP transport.
    app.state.provider_manager = ProviderManager(
        default_settings(),
        api_keys={"groq": "gsk_existing"},
        transport=make_transport(mock_api),
        environ={},
        config_path=tmp_path / "config" / "providers.json",
    )
    with TestClient(app) as test_client:
        test_client.mock_api = mock_api  # type: ignore[attr-defined]
        test_client.tmp_root = tmp_path  # type: ignore[attr-defined]
        yield test_client


def test_list_providers(client):
    response = client.get("/api/providers")
    assert response.status_code == 200
    data = response.json()
    assert [p["id"] for p in data] == ["ollama", "groq", "openrouter", "freellm", "custom"]
    ollama = next(p for p in data if p["id"] == "ollama")
    assert ollama["is_default"] is True
    groq = next(p for p in data if p["id"] == "groq")
    assert groq["has_api_key"] is True


def test_get_single_provider(client):
    response = client.get("/api/providers/ollama")
    assert response.status_code == 200
    assert response.json()["id"] == "ollama"


def test_get_unknown_provider_returns_404(client):
    response = client.get("/api/providers/nope")
    assert response.status_code == 404
    assert response.json()["error"]["type"] == "provider_error"


def test_test_provider_connection(client):
    response = client.post("/api/providers/ollama/test")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert "qwen3:0.6b" in body["models"]


def test_list_models_for_one_provider(client):
    response = client.get("/api/providers/groq/models")
    assert response.status_code == 200
    assert [m["id"] for m in response.json()] == ["model-a", "model-b"]


def test_list_all_models(client):
    response = client.get("/api/providers/models")
    assert response.status_code == 200
    ids = {m["id"] for m in response.json()}
    assert {"qwen3:0.6b", "model-a", "model-b"} <= ids


def test_task_models_table(client):
    response = client.get("/api/providers/tasks")
    assert response.status_code == 200
    assert response.json()["coding"]["model"] == "qwen2.5-coder:3b"


def test_set_and_clear_api_key(client):
    response = client.put("/api/providers/groq/key", json={"api_key": "gsk_new"})
    assert response.status_code == 200
    assert response.json()["has_api_key"] is True
    env_text = (client.tmp_root / ".env").read_text(encoding="utf-8")
    # Persisted as an authenticated ciphertext token, never as plaintext.
    assert "GROQ_API_KEY=enc:v1:" in env_text
    assert "gsk_new" not in env_text

    response = client.delete("/api/providers/groq/key")
    assert response.json()["has_api_key"] is False
    # Clearing the key also removes it from disk.
    assert "GROQ_API_KEY" not in (client.tmp_root / ".env").read_text(encoding="utf-8")


def test_api_key_round_trips_through_encrypted_env(client):
    client.put("/api/providers/groq/key", json={"api_key": "gsk_secret_value"})
    # A fresh Settings load (as on the next application start) decrypts the key.
    reloaded = Settings(
        nexus_root=str(client.tmp_root),
        _env_file=str(client.tmp_root / ".env"),
    )
    assert reloaded.provider_api_keys["groq"] == "gsk_secret_value"
    # The encryption key lives in its own git-ignored *.key file.
    assert (client.tmp_root / "database" / "secret.key").exists()


def test_set_default_provider_persists(client):
    response = client.put("/api/providers/default", json={"provider": "groq"})
    assert response.status_code == 200
    assert response.json()["is_default"] is True
    config = json.loads((client.tmp_root / "config" / "providers.json").read_text())
    assert config["default_provider"] == "groq"


def test_set_default_model(client):
    response = client.put("/api/providers/ollama/model", json={"model": "qwen3.5:4b"})
    assert response.status_code == 200
    assert response.json()["default_model"] == "qwen3.5:4b"


def test_chat_default_provider(client):
    response = client.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert response.status_code == 200
    body = response.json()
    assert body["content"] == "hello world"
    assert body["provider"] == "ollama"
    assert body["model"] == "qwen3:0.6b"


def test_chat_task_routing(client):
    response = client.post(
        "/api/chat",
        json={"messages": [{"role": "user", "content": "hi"}], "task": "coding"},
    )
    assert response.status_code == 200
    assert response.json()["model"] == "qwen2.5-coder:3b"


def test_chat_unknown_provider_404(client):
    response = client.post(
        "/api/chat",
        json={"messages": [{"role": "user", "content": "hi"}], "provider": "nope"},
    )
    assert response.status_code == 404


def test_chat_auth_error_maps_to_401(client):
    client.mock_api.force_status = 401
    response = client.post(
        "/api/chat",
        json={
            "messages": [{"role": "user", "content": "hi"}],
            "provider": "groq",
            "model": "llama-3.1-8b-instant",
        },
    )
    assert response.status_code == 401
    assert response.json()["error"]["type"] == "provider_error"


def test_chat_stream(client):
    with client.stream(
        "POST", "/api/chat/stream", json={"messages": [{"role": "user", "content": "hi"}]}
    ) as response:
        assert response.status_code == 200
        text = "".join(response.iter_text())
    assert '"type":"delta"' in text
    assert '"content":"Hel"' in text
    assert '"type":"done"' in text

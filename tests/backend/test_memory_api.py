"""Phase 10 tests: the memory studio HTTP API and memory tools via /api/tools."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nexus_backend.config_manager import Settings
from nexus_backend.main import create_app


def _make_app(tmp_path: Path, **overrides) -> TestClient:
    settings = Settings(
        nexus_root=str(tmp_path),
        nexus_db_path=str(tmp_path / "database" / "nexus.sqlite3"),
        nexus_permission_mode="guard",
        _env_file=None,
        **overrides,
    )
    return TestClient(create_app(settings))


@pytest.fixture
def client(tmp_path):
    with _make_app(tmp_path) as test_client:
        yield test_client


def _run(client: TestClient, tool: str, arguments: dict) -> dict:
    body = client.post(f"/api/tools/{tool}/run", json={"arguments": arguments}).json()
    assert body["ok"] is True, body
    return body


def test_memory_status(client):
    body = client.get("/api/memory/status").json()
    assert body["enabled"] is True
    assert body["available"] is True
    assert body["engine"]["counts"]["entries"] == 0
    assert body["engine"]["default_method"] == "keyword"


def test_memory_write_then_read_roundtrip(client):
    _run(client, "upsert_project", {"name": "nexus", "title": "Nexus"})
    _run(client, "remember", {"text": "Caches live on D", "project": "nexus", "tags": ["storage"]})
    _run(client, "set_preference", {"key": "theme", "value": "dark"})
    _run(client, "set_config", {"key": "pytest", "value": "-q"})
    _run(client, "record_task", {"title": "Build phase 10", "project": "nexus"})
    _run(client, "record_skill_usage", {"skill": "memory-management", "project": "nexus"})
    _run(client, "record_conversation_turn", {"content": "hello", "project": "nexus", "session_id": "s1"})

    assert client.get("/api/memory/projects").json()["count"] == 1
    assert client.get("/api/memory/projects/nexus").json()["name"] == "nexus"
    assert client.get("/api/memory/preferences").json()["count"] == 1
    assert client.get("/api/memory/tasks", params={"project": "nexus"}).json()["count"] == 1
    assert client.get("/api/memory/skills").json()["count"] == 1
    assert client.get("/api/memory/config").json()["count"] == 1
    assert client.get("/api/memory/conversation", params={"session_id": "s1"}).json()["count"] == 1


def test_memory_recall_and_context(client):
    _run(client, "upsert_project", {"name": "nexus", "title": "Nexus", "description": "agent"})
    _run(client, "remember", {"text": "Caches live on the D drive", "project": "nexus"})

    recall = client.post("/api/memory/recall", json={"query": "caches", "project": "nexus"}).json()
    assert recall["count"] == 1
    assert recall["hits"][0]["entry"]["text"].startswith("Caches")

    context = client.post("/api/memory/context", json={"query": "caches", "project": "nexus"}).json()
    assert context["project"]["name"] == "nexus"
    assert context["memories"] and "Caches" in context["text"]


def test_memory_recall_bad_kind(client):
    assert client.post("/api/memory/recall", json={"query": "x", "kind": "ghost"}).status_code == 400


def test_memory_project_not_found(client):
    assert client.get("/api/memory/projects/ghost").status_code == 404


def test_memory_disabled_status_and_guard(tmp_path):
    with _make_app(tmp_path, nexus_memory_enabled=False) as disabled:
        status = disabled.get("/api/memory/status").json()
        assert status["enabled"] is False
        assert status["available"] is False
        assert disabled.get("/api/memory/projects").status_code == 503
        assert disabled.post("/api/memory/recall", json={"query": "x"}).status_code == 503
        names = {t["name"] for t in disabled.get("/api/tools").json()["tools"]}
        assert "remember" not in names
        assert "memory_status" not in names
        assert "list_files" in names

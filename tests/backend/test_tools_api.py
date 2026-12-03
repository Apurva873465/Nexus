"""Phase 5 tests: the tool catalog and direct-execution HTTP API."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from nexus_backend.config_manager import Settings
from nexus_backend.main import create_app


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        nexus_root=str(tmp_path),
        nexus_db_path=str(tmp_path / "database" / "nexus.sqlite3"),
        nexus_permission_mode="guard",
        nexus_permission_approval_timeout=0.2,
        _env_file=None,
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


def test_list_tools(client):
    response = client.get("/api/tools")
    assert response.status_code == 200
    body = response.json()
    names = {tool["name"] for tool in body["tools"]}
    assert {"calculate", "read_file", "write_file", "run_command", "browser_session"} <= names
    assert body["count"] == len(body["tools"])


def test_list_tools_by_category(client):
    response = client.get("/api/tools", params={"category": "filesystem"})
    assert response.status_code == 200
    tools = response.json()["tools"]
    assert tools and all(tool["category"] == "filesystem" for tool in tools)
    assert "write_file" in {tool["name"] for tool in tools}


def test_search_tools(client):
    response = client.get("/api/tools", params={"query": "calculate"})
    assert response.status_code == 200
    names = [tool["name"] for tool in response.json()["tools"]]
    assert names == ["calculate"]


def test_list_categories(client):
    response = client.get("/api/tools/categories")
    assert response.status_code == 200
    categories = response.json()
    assert "filesystem" in categories
    assert "write_file" in categories["filesystem"]


def test_run_safe_tool(client):
    response = client.post("/api/tools/calculate/run", json={"arguments": {"expression": "2+2"}})
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert "= 4" in body["output"]
    assert body["approval"] == "auto"


def test_run_unknown_tool(client):
    response = client.post("/api/tools/ghost/run", json={"arguments": {}})
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert "Unknown tool" in body["error"]


def test_run_write_file_auto_approved_and_audited(client, tmp_path):
    response = client.post(
        "/api/tools/write_file/run",
        json={"arguments": {"path": "hello.txt", "content": "hi"}},
    )
    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert (tmp_path / "hello.txt").read_text(encoding="utf-8") == "hi"

    audit = client.get("/api/permissions/audit").json()
    assert any(entry["tool"] == "write_file" and entry["ok"] for entry in audit)


def test_run_risky_tool_expires_without_approval(client):
    # run_command is risky, so guard mode holds it; the short approval timeout
    # expires and the call is denied (fail-safe) without ever running.
    response = client.post(
        "/api/tools/run_command/run", json={"arguments": {"command": "echo hi"}}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert body["denied"] is True
    assert body["approval"] == "expired"

    history = client.get(
        "/api/permissions/approvals/history", params={"status": "expired"}
    ).json()
    assert len(history) == 1
    assert history[0]["tool_name"] == "run_command"

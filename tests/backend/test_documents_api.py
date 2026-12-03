"""Phase 9 tests: the document studio HTTP API and document tools via /api/tools."""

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


def test_documents_status(client):
    body = client.get("/api/documents/status").json()
    assert body["enabled"] is True
    assert body["available"] is True
    assert set(body["engine"]["formats"]) == {"pdf", "docx", "xlsx", "pptx", "csv", "txt", "md"}


def test_documents_templates(client):
    body = client.get("/api/documents/templates").json()
    assert body["count"] == 13
    names = {t["name"] for t in body["templates"]}
    assert {"report", "invoice", "budget", "pitch-deck"} <= names


def test_documents_templates_filter_and_bad_kind(client):
    only = client.get("/api/documents/templates", params={"kind": "spreadsheet"}).json()
    assert only["templates"] and all(t["kind"] == "spreadsheet" for t in only["templates"])
    assert client.get("/api/documents/templates", params={"kind": "ghost"}).status_code == 400


def test_documents_inspect_rejects_escape(client):
    response = client.post("/api/documents/inspect", json={"path": "../../outside.md"})
    assert response.status_code == 400


def test_documents_inspect_missing_file(client):
    assert client.post("/api/documents/inspect", json={"path": "ghost.md"}).status_code == 404


def test_documents_inspect_roundtrip(client, tmp_path):
    (tmp_path / "note.md").write_text("# Title\n\nBody text.\n", encoding="utf-8")
    body = client.post("/api/documents/inspect", json={"path": "note.md"}).json()
    assert body["format"] == "md"
    assert body["kind"] == "document"
    assert body["title"] == "Title"


def test_create_document_via_tools_api(client):
    response = client.post(
        "/api/tools/create_document/run",
        json={
            "arguments": {
                "output": "report.docx",
                "title": "Report",
                "content": "# Summary\n\nBody paragraph.\n\n- item",
            }
        },
    )
    body = response.json()
    assert body["ok"] is True
    assert "report.docx" in body["output"]


def test_documents_disabled_status_and_guard(tmp_path):
    with _make_app(tmp_path, nexus_document_enabled=False) as disabled:
        status = disabled.get("/api/documents/status").json()
        assert status["enabled"] is False
        assert status["available"] is False
        assert disabled.post("/api/documents/inspect", json={"path": "x.md"}).status_code == 503
        names = {t["name"] for t in disabled.get("/api/tools").json()["tools"]}
        assert "create_document" not in names
        assert "create_presentation" not in names
        assert "list_files" in names

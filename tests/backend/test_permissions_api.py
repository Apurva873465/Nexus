"""Phase 5 tests: the permissions / approvals / audit HTTP API."""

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
        _env_file=None,
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


def test_get_permissions(client):
    response = client.get("/api/permissions")
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "guard"
    assert body["policy"]["mode"] == "guard"


def test_update_permission_mode(client):
    response = client.put("/api/permissions", json={"mode": "auto"})
    assert response.status_code == 200
    assert response.json()["mode"] == "auto"


def test_update_permission_denied_tools(client):
    response = client.put("/api/permissions", json={"denied_tools": ["rm", "kill"]})
    assert response.status_code == 200
    assert response.json()["denied_tools"] == ["rm", "kill"]


def test_update_permission_rejects_bad_mode(client):
    response = client.put("/api/permissions", json={"mode": "bogus"})
    assert response.status_code == 422


def test_list_pending_approvals_empty(client):
    response = client.get("/api/permissions/approvals")
    assert response.status_code == 200
    assert response.json() == []


def test_approval_history_empty(client):
    response = client.get("/api/permissions/approvals/history")
    assert response.status_code == 200
    assert response.json() == []


def test_approval_history_rejects_bad_status(client):
    response = client.get("/api/permissions/approvals/history?status=bogus")
    assert response.status_code == 422


def test_resolve_unknown_approval_404(client):
    response = client.post("/api/permissions/approvals/missing", json={"approved": True})
    assert response.status_code == 404


def test_audit_log_empty(client):
    response = client.get("/api/permissions/audit")
    assert response.status_code == 200
    assert response.json() == []

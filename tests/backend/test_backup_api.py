"""Phase 12 tests: the backup & restore HTTP API."""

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


@pytest.fixture()
def client(tmp_path):
    with _make_app(tmp_path) as test_client:
        yield test_client


def test_backup_status_and_empty_list(client: TestClient) -> None:
    status = client.get("/api/backup/status").json()
    assert status["enabled"] is True
    assert status["count"] == 0
    assert status["latest"] is None
    listing = client.get("/api/backup").json()
    assert listing == {"backups": [], "count": 0}


def test_backup_create_list_inspect_roundtrip(client: TestClient) -> None:
    created = client.post("/api/backup", json={"label": "manual"}).json()
    assert created["label"] == "manual"
    assert created["name"].endswith(".nexusbackup.zip")

    listing = client.get("/api/backup").json()
    assert listing["count"] == 1
    assert listing["backups"][0]["name"] == created["name"]

    inspected = client.get(f"/api/backup/{created['name']}").json()
    assert inspected["manifest"]["version"] == 1
    names = {f["name"] for f in inspected["manifest"]["files"]}
    assert "database/nexus.sqlite3" in names


def test_backup_restore_requires_confirm(client: TestClient) -> None:
    created = client.post("/api/backup", json={}).json()
    response = client.post(f"/api/backup/{created['name']}/restore")
    assert response.status_code == 400


def test_backup_delete_requires_confirm(client: TestClient) -> None:
    created = client.post("/api/backup", json={}).json()
    assert client.delete(f"/api/backup/{created['name']}").status_code == 400
    assert client.delete(f"/api/backup/{created['name']}", params={"confirm": "true"}).status_code == 200
    assert client.get("/api/backup").json()["count"] == 0


def test_backup_inspect_unknown_is_404(client: TestClient) -> None:
    assert client.get("/api/backup/ghost").status_code == 404


def test_backup_restore_roundtrip(client: TestClient, tmp_path: Path) -> None:
    # Write some memory state, snapshot it, diverge it, then restore via HTTP.
    run = client.post("/api/tools/remember/run", json={"arguments": {"text": "keep me"}})
    assert run.json()["ok"] is True
    created = client.post("/api/backup", json={"label": "before"}).json()

    run = client.post("/api/tools/remember/run", json={"arguments": {"text": "discard me"}})
    assert run.json()["ok"] is True
    assert client.get("/api/memory/status").json()["engine"]["counts"]["entries"] == 2

    restored = client.post(
        f"/api/backup/{created['name']}/restore", params={"confirm": "true"}
    ).json()
    assert restored["restart_required"] is True
    assert restored["safety_backup"]


def test_backup_disabled_returns_503(tmp_path: Path) -> None:
    with _make_app(tmp_path, nexus_backup_enabled=False) as disabled:
        status = disabled.get("/api/backup/status").json()
        assert status["enabled"] is False
        assert status["count"] == 0
        assert disabled.post("/api/backup", json={}).status_code == 503
        assert disabled.get("/api/backup").status_code == 503

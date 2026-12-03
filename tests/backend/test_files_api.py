"""Phase 11 tests: the workspace file-browsing HTTP API (`/api/files`)."""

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
        _env_file=None,
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


def test_list_directory_folders_first(client, tmp_path):
    (tmp_path / "mydir").mkdir()
    (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")
    response = client.get("/api/files/list", params={"path": "."})
    assert response.status_code == 200
    body = response.json()
    names = [entry["name"] for entry in body["entries"]]
    assert {"mydir", "notes.txt"} <= set(names)
    # Directories are listed before files.
    assert names.index("mydir") < names.index("notes.txt")
    assert body["path"] == "."
    assert body["count"] >= 2


def test_list_rejects_workspace_escape(client):
    response = client.get("/api/files/list", params={"path": "../"})
    assert response.status_code == 400


def test_list_file_is_not_a_directory(client, tmp_path):
    (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")
    response = client.get("/api/files/list", params={"path": "notes.txt"})
    assert response.status_code == 400


def test_read_text_preview(client, tmp_path):
    (tmp_path / "notes.txt").write_text("hello world", encoding="utf-8")
    response = client.get("/api/files/read", params={"path": "notes.txt"})
    assert response.status_code == 200
    body = response.json()
    assert body["text"] == "hello world"
    assert body["truncated"] is False
    assert body["bytes"] == len("hello world")


def test_read_text_preview_truncates(client, tmp_path):
    (tmp_path / "big.txt").write_text("abcdef", encoding="utf-8")
    response = client.get(
        "/api/files/read", params={"path": "big.txt", "max_bytes": 3}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["text"] == "abc"
    assert body["truncated"] is True


def test_read_missing_file_returns_404(client):
    response = client.get("/api/files/read", params={"path": "ghost.txt"})
    assert response.status_code == 404


def test_download_streams_bytes(client, tmp_path):
    payload = b"\x89PNG\r\n\x1a\n"
    (tmp_path / "logo.png").write_bytes(payload)
    response = client.get("/api/files/download", params={"path": "logo.png"})
    assert response.status_code == 200
    assert response.content == payload
    assert response.headers["content-type"].startswith("image/png")

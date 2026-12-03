"""Phase 7 tests: the image studio HTTP API and image tools via /api/tools."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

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


def _make_image(tmp_path: Path, name: str = "sample.png") -> Path:
    target = tmp_path / name
    Image.new("RGB", (128, 96), (30, 120, 200)).save(target)
    return target


def test_image_status(client):
    body = client.get("/api/images/status").json()
    assert body["enabled"] is True
    assert body["available"] is True
    assert "pillow" in body["engine"]


def test_image_profiles(client):
    body = client.get("/api/images/profiles").json()
    assert body["count"] == 15
    names = {p["name"] for p in body["profiles"]}
    assert {"png", "youtube_thumbnail", "instagram_square"} <= names


def test_image_capabilities_and_filter(client):
    body = client.get("/api/images/capabilities").json()
    assert body["count"] == 10
    edit = client.get("/api/images/capabilities", params={"kind": "edit"}).json()
    assert edit["capabilities"] and all(c["kind"] == "edit" for c in edit["capabilities"])


def test_image_inspect_rejects_escape(client):
    response = client.post("/api/images/inspect", json={"path": "../../outside.png"})
    assert response.status_code == 400


def test_image_inspect_missing_file(client):
    assert client.post("/api/images/inspect", json={"path": "ghost.png"}).status_code == 404


def test_image_inspect_roundtrip(client, tmp_path):
    _make_image(tmp_path)
    body = client.post("/api/images/inspect", json={"path": "sample.png"}).json()
    assert body["width"] == 128
    assert body["format"] == "PNG"


def test_image_list_profiles_via_tools_api(client):
    response = client.post("/api/tools/list_image_profiles/run", json={"arguments": {}})
    body = response.json()
    assert body["ok"] is True
    assert "youtube_thumbnail" in body["output"]


def test_image_generate_via_tools_api(client):
    response = client.post(
        "/api/tools/generate_image/run",
        json={
            "arguments": {
                "prompt": "a green hill",
                "output": "gen.png",
                "width": 64,
                "height": 64,
            }
        },
    )
    body = response.json()
    assert body["ok"] is True
    assert "Generated image" in body["output"]


def test_image_disabled_status_and_guard(tmp_path):
    with _make_app(tmp_path, nexus_image_enabled=False) as disabled:
        status = disabled.get("/api/images/status").json()
        assert status["enabled"] is False
        assert status["available"] is False
        assert disabled.post("/api/images/inspect", json={"path": "x.png"}).status_code == 503
        names = {t["name"] for t in disabled.get("/api/tools").json()["tools"]}
        assert "generate_image" not in names
        assert "resize_image" not in names
        assert "list_files" in names

"""Phase 6 tests: the media studio HTTP API and media tools via /api/tools."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core.media import FFmpegClient
from nexus_backend.config_manager import Settings
from nexus_backend.main import create_app

_ffmpeg = FFmpegClient()
requires_ffmpeg = pytest.mark.skipif(
    not _ffmpeg.available, reason="FFmpeg/ffprobe are not available on this machine."
)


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


def _make_clip(tmp_path: Path, name: str = "sample.mp4") -> Path:
    target = tmp_path / name
    args = [
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=320x240:rate=30:duration=2",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=2",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(target),
    ]
    result = asyncio.run(FFmpegClient().run(args, timeout=180.0))
    assert result.ok, result.tail()
    return target


def test_media_status(client):
    response = client.get("/api/media/status")
    assert response.status_code == 200
    body = response.json()
    assert body["enabled"] is True
    assert "ffmpeg" in body


def test_media_profiles(client):
    body = client.get("/api/media/profiles").json()
    assert body["count"] == 8
    names = {p["name"] for p in body["profiles"]}
    assert {"youtube_shorts", "tiktok", "preview_480p"} <= names


def test_media_capabilities_and_filter(client):
    body = client.get("/api/media/capabilities").json()
    assert body["count"] == 11
    edit = client.get("/api/media/capabilities", params={"kind": "edit"}).json()
    assert edit["capabilities"] and all(c["kind"] == "edit" for c in edit["capabilities"])


def test_media_renders_empty(client):
    body = client.get("/api/media/renders").json()
    assert body["jobs"] == []
    assert body["count"] == 0


def test_render_job_not_found(client):
    assert client.get("/api/media/renders/ghost").status_code == 404
    assert client.post("/api/media/renders/ghost/cancel").status_code == 404


def test_media_inspect_rejects_escape(client):
    response = client.post("/api/media/inspect", json={"path": "../../outside.mp4"})
    assert response.status_code == 400


@requires_ffmpeg
def test_media_inspect_roundtrip(client, tmp_path):
    _make_clip(tmp_path)
    response = client.post("/api/media/inspect", json={"path": "sample.mp4"})
    assert response.status_code == 200
    body = response.json()
    assert body["kind"] == "video"
    assert body["streams"]


@requires_ffmpeg
def test_media_inspect_missing_file(client):
    response = client.post("/api/media/inspect", json={"path": "ghost.mp4"})
    assert response.status_code == 404


@requires_ffmpeg
def test_media_tool_list_profiles_via_tools_api(client):
    response = client.post("/api/tools/list_export_profiles/run", json={"arguments": {}})
    body = response.json()
    assert body["ok"] is True
    assert "youtube_shorts" in body["output"]


def test_create_storyboard_via_tools_api(client, tmp_path):
    response = client.post(
        "/api/tools/create_storyboard/run",
        json={"arguments": {"title": "Clip", "script": "One. Two."}},
    )
    body = response.json()
    assert body["ok"] is True
    assert "Storyboard" in body["output"]
    assert (tmp_path / "outputs" / "videos" / "clip.json").exists()


def test_media_disabled_status_and_guard(tmp_path):
    with _make_app(tmp_path, nexus_media_enabled=False) as disabled:
        status = disabled.get("/api/media/status").json()
        assert status["enabled"] is False
        assert status["available"] is False
        # Inspection needs the studio -> 503 when the media studio is disabled.
        assert disabled.post("/api/media/inspect", json={"path": "x.mp4"}).status_code == 503
        # The media tools are unregistered entirely when the studio is disabled,
        # while the non-media tool set remains available.
        names = {t["name"] for t in disabled.get("/api/tools").json()["tools"]}
        assert "trim_video" not in names
        assert "assemble_video" not in names
        assert "list_files" in names

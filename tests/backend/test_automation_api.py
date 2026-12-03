"""Phase 8 tests: the automation HTTP API."""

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
        nexus_permission_approval_timeout=0.2,
        _env_file=None,
        **overrides,
    )
    return TestClient(create_app(settings))


@pytest.fixture
def client(tmp_path):
    with _make_app(tmp_path) as test_client:
        yield test_client


def test_automation_status(client):
    body = client.get("/api/automation/status").json()
    assert body["enabled"] is True
    assert len(body["browser"]["actions"]) == 26
    assert len(body["desktop"]["actions"]) == 16
    assert body["forbidden_actions"]


def test_automation_actions(client):
    body = client.get("/api/automation/actions").json()
    assert "navigate" in body["browser"]
    assert "click" in body["desktop"]
    assert "bypass_captcha" in body["forbidden"]


def test_automation_history_starts_empty(client):
    body = client.get("/api/automation/history").json()
    assert body["enabled"] is True
    assert body["history"] == []
    assert body["count"] == 0


def test_automation_classify_browser_payment_flow(client):
    body = client.get(
        "/api/automation/classify",
        params={"kind": "browser", "action": "navigate", "url": "https://shop.com/checkout"},
    ).json()
    assert body["risky"] is True
    assert body["sensitive"] == "payment/auth flow"


def test_automation_classify_desktop_safe(client):
    body = client.get(
        "/api/automation/classify", params={"kind": "desktop", "action": "position"}
    ).json()
    assert body["risky"] is False


def test_automation_tools_registered_via_tools_api(client):
    names = {t["name"] for t in client.get("/api/tools").json()["tools"]}
    assert {
        "automation_status",
        "browser_session",
        "browser_navigate",
        "browser_interact",
        "browser_read",
        "browser_capture",
        "desktop_control",
        "desktop_screen",
    } <= names


def test_automation_disabled_removes_tools(tmp_path):
    with _make_app(tmp_path, nexus_automation_enabled=False) as disabled:
        assert disabled.get("/api/automation/status").json()["enabled"] is False
        names = {t["name"] for t in disabled.get("/api/tools").json()["tools"]}
        assert "browser_session" not in names
        assert "desktop_control" not in names
        assert "calculate" in names

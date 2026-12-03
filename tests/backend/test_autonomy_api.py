"""Tests for the Phase 13 autonomy HTTP API (``/api/autonomy``)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from core.autonomy.schemas import SpecialistResult
from nexus_backend.config_manager import Settings
from nexus_backend.main import create_app


class FakeDispatcher:
    """Deterministic dispatcher so the API tests never call a provider."""

    async def dispatch(self, spec, instruction, *, history=None, provider=None, model=None):
        return SpecialistResult(
            role=spec.role,
            instruction=instruction,
            status="completed",
            output=f"ok: {instruction}",
        )


@pytest.fixture
def client(tmp_path):
    clients: list[TestClient] = []

    def _make(**overrides):
        (tmp_path / "database").mkdir(parents=True, exist_ok=True)
        (tmp_path / "config").mkdir(parents=True, exist_ok=True)
        settings = Settings(
            nexus_root=str(tmp_path),
            nexus_db_path=str(tmp_path / "database" / "nexus.sqlite3"),
            _env_file=None,
            **overrides,
        )
        app = create_app(settings)
        if app.state.autonomy is not None:
            app.state.autonomy.coordinator.dispatcher = FakeDispatcher()
            app.state.autonomy.workflow_runner.dispatcher = FakeDispatcher()
        test_client = TestClient(app)
        test_client.__enter__()
        clients.append(test_client)
        return test_client, app

    yield _make
    for test_client in clients:
        test_client.__exit__(None, None, None)


def test_status(client):
    test_client, _ = client()
    response = test_client.get("/api/autonomy/status")
    assert response.status_code == 200
    body = response.json()
    assert body["enabled"] is True
    assert len(body["specialists"]) == 5
    assert "research-report" in body["workflows"]


def test_specialists(client):
    test_client, _ = client()
    response = test_client.get("/api/autonomy/specialists")
    assert response.status_code == 200
    roles = {spec["role"] for spec in response.json()["specialists"]}
    assert roles == {"general", "research", "coding", "media", "quality"}


def test_plan(client):
    test_client, _ = client()
    response = test_client.post("/api/autonomy/plan", json={"message": "Research AI then code it"})
    assert response.status_code == 200
    assert [d["role"] for d in response.json()["delegations"]] == ["research", "coding"]
    assert test_client.post("/api/autonomy/plan", json={}).status_code == 422


def test_workflows_list_get_and_404(client):
    test_client, _ = client()
    listing = test_client.get("/api/autonomy/workflows")
    assert listing.status_code == 200 and listing.json()["count"] >= 1

    definition = test_client.get("/api/autonomy/workflows/research-report")
    assert definition.status_code == 200 and definition.json()["id"] == "research-report"

    assert test_client.get("/api/autonomy/workflows/ghost").status_code == 404


def test_coordinate_and_run_workflow(client):
    test_client, _ = client()
    response = test_client.post("/api/autonomy/coordinate", json={"message": "Research X then code Y"})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed" and body["completed"] is True

    run = test_client.post("/api/autonomy/workflows/research-report/run")
    assert run.status_code == 200 and run.json()["status"] == "completed"
    assert test_client.post("/api/autonomy/workflows/ghost/run").status_code == 404


def test_jobs_endpoints(client):
    test_client, _ = client()
    assert test_client.get("/api/autonomy/jobs").json()["count"] == 0
    assert test_client.get("/api/autonomy/jobs/missing").status_code == 404

    response = test_client.post("/api/autonomy/jobs/workflow", json={"workflow_id": "research-report"})
    assert response.status_code == 200
    assert response.json()["kind"] == "workflow"
    assert test_client.post(
        "/api/autonomy/jobs/workflow", json={"workflow_id": "ghost"}
    ).status_code == 404


def test_schedules_lifecycle(client):
    test_client, _ = client()
    response = test_client.post(
        "/api/autonomy/schedules",
        json={"workflow_id": "research-report", "interval_seconds": 60},
    )
    assert response.status_code == 200
    schedule_id = response.json()["id"]
    assert test_client.get("/api/autonomy/schedules").json()["count"] == 1

    toggled = test_client.post(f"/api/autonomy/schedules/{schedule_id}/enabled?enabled=false")
    assert toggled.status_code == 200 and toggled.json()["enabled"] is False

    assert test_client.delete(f"/api/autonomy/schedules/{schedule_id}").status_code == 200
    assert test_client.delete(f"/api/autonomy/schedules/{schedule_id}").status_code == 404
    assert test_client.post(
        "/api/autonomy/schedules", json={"workflow_id": "ghost", "interval_seconds": 60}
    ).status_code == 404


def test_diagnose(client):
    test_client, _ = client()
    response = test_client.post("/api/autonomy/diagnose", json={"error": "SyntaxError: bad"})
    assert response.status_code == 200
    assert response.json()["category"] == "syntax_error"


def test_marketplace_empty_and_confirm_guard(client):
    test_client, _ = client()
    assert test_client.get("/api/autonomy/marketplace").json()["count"] == 0
    assert test_client.get("/api/autonomy/marketplace/installed").json()["count"] == 0
    assert test_client.get("/api/autonomy/marketplace/search?q=x").json()["count"] == 0
    # Removal is destructive and must be confirmed.
    assert test_client.delete("/api/autonomy/marketplace/anything").status_code == 428


def test_plugins_and_remote(client):
    test_client, _ = client()
    plugins = test_client.get("/api/autonomy/plugins")
    assert plugins.status_code == 200
    assert plugins.json() == {"plugins": [], "count": 0, "allowed": False}

    remote = test_client.get("/api/autonomy/remote")
    assert remote.status_code == 200 and remote.json()["enabled"] is False


def test_disabled_autonomy(client):
    test_client, _ = client(nexus_autonomy_enabled=False)
    assert test_client.get("/api/autonomy/status").json() == {"enabled": False}
    assert test_client.get("/api/autonomy/specialists").status_code == 503

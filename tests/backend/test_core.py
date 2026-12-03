"""Phase 1 tests: core architecture (config, logging, workspace, database,
health endpoints and error handling)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import Query
from fastapi.testclient import TestClient

from nexus_backend.config_manager import Settings
from nexus_backend.database import SCHEMA_VERSION, Database
from nexus_backend.logger import _redact, get_logger, setup_logging
from nexus_backend.main import create_app
from nexus_backend.workspace import Workspace


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    return Settings(
        nexus_root=str(tmp_path),
        nexus_db_path=str(tmp_path / "database" / "nexus.sqlite3"),
        nexus_log_level="INFO",
        nexus_cors_origins="http://localhost:1420",
    )


@pytest.fixture()
def client(settings: Settings):
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


# --- config ----------------------------------------------------------------
def test_db_path_default_derivation(tmp_path: Path) -> None:
    # Disable the project .env so we test the pure default-derivation logic.
    s = Settings(nexus_root=str(tmp_path), _env_file=None)
    assert s.db_path == tmp_path / "database" / "nexus.sqlite3"


def test_log_level_validation_rejects_bad_value(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        Settings(nexus_root=str(tmp_path), nexus_log_level="LOUD")


def test_environment_validation(settings: Settings) -> None:
    problems = settings.validate_environment()
    assert any("Missing required directory" in p for p in problems)
    Workspace(settings.nexus_root).ensure_structure()
    assert settings.validate_environment() == []


# --- workspace -------------------------------------------------------------
def test_workspace_creates_structure(settings: Settings) -> None:
    workspace = Workspace(settings.nexus_root)
    created = workspace.ensure_structure()
    assert len(created) > 0
    assert (settings.nexus_root / "outputs" / "videos").is_dir()
    assert workspace.is_within_workspace(workspace.root / "outputs" / "images")
    assert not workspace.is_within_workspace("C:/Windows/System32")


def test_workspace_rejects_unknown_output_kind(settings: Settings) -> None:
    with pytest.raises(ValueError):
        Workspace(settings.nexus_root).output_dir("music")


# --- database --------------------------------------------------------------
def test_database_initialize_and_health(settings: Settings) -> None:
    db = Database(settings.db_path)
    assert db.health_check()
    db.initialize()
    assert db.db_path.exists()
    assert db.schema_version() == SCHEMA_VERSION
    assert db.health_check()
    db.dispose()


def test_database_initialize_is_idempotent(settings: Settings) -> None:
    # Simulates repeated application startups against the same database file.
    db = Database(settings.db_path)
    db.initialize()
    db.initialize()
    db.initialize()
    assert db.schema_version() == SCHEMA_VERSION
    db.dispose()


# --- logging ---------------------------------------------------------------
def test_logger_redacts_secrets() -> None:
    out = _redact("key=sk-abcd1234efgh and gsk_12345678xyz")
    assert "sk-abcd1234efgh" not in out
    assert "gsk_12345678xyz" not in out
    assert "REDACTED" in out


def test_logger_writes_file(settings: Settings) -> None:
    log = setup_logging(settings, force=True)
    get_logger("test").info("phase1-marker")
    for handler in log.handlers:
        handler.flush()
    logfile = settings.nexus_root / "logs" / "nexus.log"
    assert logfile.exists()
    assert "phase1-marker" in logfile.read_text(encoding="utf-8")


# --- HTTP endpoints --------------------------------------------------------
def test_root_endpoint(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["app"] == "Nexus"


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["env"] == "development"


def test_full_health_endpoint(client: TestClient) -> None:
    response = client.get("/api/health/full")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert all(body["checks"].values())


# --- error handling --------------------------------------------------------
def test_unknown_route_error_envelope(client: TestClient) -> None:
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["type"] == "http_error"
    assert error["status"] == 404


def test_validation_error_envelope(settings: Settings) -> None:
    app = create_app(settings)

    @app.get("/api/validate-test")
    async def _validate_test(n: int = Query(...)) -> dict[str, int]:
        return {"n": n}

    with TestClient(app) as test_client:
        response = test_client.get("/api/validate-test")
    assert response.status_code == 422
    assert response.json()["error"]["type"] == "validation_error"


def test_unhandled_error_envelope(settings: Settings) -> None:
    app = create_app(settings)
    with TestClient(app, raise_server_exceptions=False) as test_client:
        response = test_client.get("/api/debug/boom")
    assert response.status_code == 500
    assert response.json()["error"]["type"] == "unhandled_error"

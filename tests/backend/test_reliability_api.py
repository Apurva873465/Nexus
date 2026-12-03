"""Phase 12 tests: reliability & security hardening.

Covers the items that are not already exercised elsewhere: HTTP security
headers, SQLite connection PRAGMAs, database recovery / restart idempotency, and
secret redaction in approval arguments.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from core.permissions.approvals import redact_arguments
from nexus_backend.config_manager import Settings
from nexus_backend.database import SCHEMA_VERSION, Database
from nexus_backend.main import create_app


def _settings(tmp_path: Path, **overrides) -> Settings:
    return Settings(
        nexus_root=str(tmp_path),
        nexus_db_path=str(tmp_path / "database" / "nexus.sqlite3"),
        nexus_permission_mode="guard",
        _env_file=None,
        **overrides,
    )


# --- security headers ------------------------------------------------------
def test_security_headers_present(tmp_path: Path) -> None:
    with TestClient(create_app(_settings(tmp_path))) as client:
        response = client.get("/api/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Cross-Origin-Opener-Policy"] == "same-origin"
    assert "default-src 'none'" in response.headers["Content-Security-Policy"]


def test_security_headers_present_on_errors(tmp_path: Path) -> None:
    # Error responses pass through the same middleware.
    with TestClient(create_app(_settings(tmp_path))) as client:
        response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert response.headers["X-Content-Type-Options"] == "nosniff"


# --- SQLite tuning ---------------------------------------------------------
def test_sqlite_pragmas_applied(tmp_path: Path) -> None:
    db = Database(tmp_path / "database" / "nexus.sqlite3")
    db.initialize()
    with db.engine.connect() as connection:
        assert str(connection.execute(text("PRAGMA journal_mode")).scalar()).lower() == "wal"
        assert connection.execute(text("PRAGMA foreign_keys")).scalar() == 1
    db.dispose()


# --- database recovery & restart idempotency -------------------------------
def test_database_recovers_after_dispose(tmp_path: Path) -> None:
    db_path = tmp_path / "database" / "nexus.sqlite3"
    first = Database(db_path)
    first.initialize()
    first.dispose()

    # Simulate an application restart against the same file.
    second = Database(db_path)
    second.initialize()
    assert second.health_check()
    assert second.schema_version() == SCHEMA_VERSION
    second.dispose()


def test_concurrent_databases_share_one_file(tmp_path: Path) -> None:
    # WAL + busy_timeout let a second connection read while the first is open.
    db_path = tmp_path / "database" / "nexus.sqlite3"
    primary = Database(db_path)
    primary.initialize()
    secondary = Database(db_path)
    assert secondary.health_check()
    primary.dispose()
    secondary.dispose()


def test_restart_idempotency_of_app(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    # Two consecutive startups against the same root must both succeed.
    with TestClient(create_app(settings)) as first:
        assert first.get("/api/health").json()["status"] == "ok"
    with TestClient(create_app(settings)) as second:
        assert second.get("/api/health/full").json()["status"] == "ok"


# --- error recovery --------------------------------------------------------
def test_app_survives_an_unhandled_error(tmp_path: Path) -> None:
    with TestClient(create_app(_settings(tmp_path)), raise_server_exceptions=False) as client:
        boom = client.get("/api/debug/boom")
        assert boom.status_code == 500
        assert boom.json()["error"]["type"] == "unhandled_error"
        # The application is still healthy after the failure.
        assert client.get("/api/health").json()["status"] == "ok"


def test_app_survives_a_failing_tool_call(tmp_path: Path) -> None:
    with TestClient(create_app(_settings(tmp_path))) as client:
        # Reading a file that does not exist must fail without crashing the app.
        failed = client.post("/api/tools/read_file/run", json={"arguments": {"path": "ghost.txt"}})
        assert failed.status_code in (200, 400, 404, 422)
        assert client.get("/api/health").json()["status"] == "ok"


# --- secret redaction ------------------------------------------------------
def test_approval_arguments_are_redacted() -> None:
    redacted = redact_arguments(
        {"api_key": "super-secret", "nested": {"token": "abc123", "keep": 7}, "count": 3}
    )
    assert redacted["api_key"] == "***redacted***"
    assert redacted["nested"]["token"] == "***redacted***"
    assert redacted["nested"]["keep"] == 7
    assert redacted["count"] == 3

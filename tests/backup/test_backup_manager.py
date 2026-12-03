"""Phase 12 tests: the backup & restore manager (no live HTTP app).

These exercise :class:`~core.backup.manager.BackupManager` directly against a
temporary workspace, so database file handles are released before a restore and
the round-trip is deterministic on every platform.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from core.backup import (
    ARCHIVE_SUFFIX,
    MANIFEST_NAME,
    BackupManager,
    BackupNotFoundError,
    BackupValidationError,
)
from nexus_backend.database import Database


def _manager(root: Path, *, max_archives: int = 20, enabled: bool = True) -> BackupManager:
    return BackupManager(
        workspace_root=root,
        backup_dir=root / "backups",
        db_path=root / "database" / "nexus.sqlite3",
        memory_db_path=root / "database" / "memory.sqlite3",
        config_dir=root / "config",
        app_version="9.9.9",
        max_archives=max_archives,
        enabled=enabled,
    )


@pytest.fixture()
def workspace(tmp_path: Path) -> Path:
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "providers.json").write_text(
        json.dumps({"default_provider": "groq"}), encoding="utf-8"
    )
    db = Database(tmp_path / "database" / "nexus.sqlite3")
    db.initialize()
    db.dispose()
    return tmp_path


def test_create_list_inspect(workspace: Path) -> None:
    manager = _manager(workspace)
    created = manager.create(label="first backup")

    assert created["name"].endswith(ARCHIVE_SUFFIX)
    assert created["label"] == "first backup"
    assert created["app_version"] == "9.9.9"
    assert created["schema_version"] == 2
    assert created["file_count"] >= 2  # database + config

    listing = manager.list()
    assert len(listing) == 1
    assert listing[0]["name"] == created["name"]

    inspected = manager.inspect(created["name"])
    assert inspected["manifest"]["version"] == 1
    names = {f["name"] for f in inspected["manifest"]["files"]}
    assert "database/nexus.sqlite3" in names
    assert "config/providers.json" in names


def test_archive_contains_manifest(workspace: Path) -> None:
    manager = _manager(workspace)
    created = manager.create()
    archive = workspace / "backups" / created["name"]
    with zipfile.ZipFile(archive) as zf:
        assert MANIFEST_NAME in zf.namelist()
        assert any(name.startswith("payload/") for name in zf.namelist())


def test_status_reports_latest(workspace: Path) -> None:
    manager = _manager(workspace)
    assert manager.status()["count"] == 0
    created = manager.create()
    status = manager.status()
    assert status["count"] == 1
    assert status["latest"] == created["name"]
    assert status["max_archives"] == 20


def test_restore_roundtrip(workspace: Path) -> None:
    manager = _manager(workspace)
    created = manager.create(label="snapshot")

    # Diverge the live config, then restore it.
    config_file = workspace / "config" / "providers.json"
    config_file.write_text(json.dumps({"default_provider": "openai"}), encoding="utf-8")

    result = manager.restore(created["name"], confirm=True)
    assert result["restart_required"] is True
    assert "config/providers.json" in result["restored"]
    assert json.loads(config_file.read_text(encoding="utf-8"))["default_provider"] == "groq"

    # The safety backup was written before the restore.
    names = {item["name"] for item in manager.list()}
    assert result["safety_backup"] in names
    assert created["name"] in names


def test_restore_requires_confirmation(workspace: Path) -> None:
    manager = _manager(workspace)
    created = manager.create()
    with pytest.raises(BackupValidationError):
        manager.restore(created["name"])


def test_delete_requires_confirmation(workspace: Path) -> None:
    manager = _manager(workspace)
    created = manager.create()
    with pytest.raises(BackupValidationError):
        manager.delete(created["name"])
    assert manager.delete(created["name"], confirm=True)["deleted"] == created["name"]
    assert manager.list() == []


def test_missing_backup_raises(workspace: Path) -> None:
    manager = _manager(workspace)
    with pytest.raises(BackupNotFoundError):
        manager.inspect("ghost")


def test_traversal_name_is_contained(workspace: Path) -> None:
    manager = _manager(workspace)
    # A traversal attempt collapses to a bare name inside the backup directory.
    with pytest.raises(BackupNotFoundError):
        manager.inspect("../../etc/passwd")


def test_checksum_tamper_is_detected(workspace: Path) -> None:
    manager = _manager(workspace)
    created = manager.create()
    archive = workspace / "backups" / created["name"]

    # Rewrite the archive with a manifest whose checksum no longer matches.
    with zipfile.ZipFile(archive) as zf:
        entries = {name: zf.read(name) for name in zf.namelist()}
    manifest = json.loads(entries[MANIFEST_NAME])
    manifest["files"][0]["sha256"] = "0" * 64
    entries[MANIFEST_NAME] = json.dumps(manifest).encode("utf-8")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)

    with pytest.raises(BackupValidationError):
        manager.restore(created["name"], confirm=True)


def test_retention_prunes_oldest(workspace: Path) -> None:
    manager = _manager(workspace, max_archives=2)
    names = [manager.create(label=f"job-{i}")["name"] for i in range(4)]
    remaining = {item["name"] for item in manager.list()}
    assert len(remaining) == 2
    # The two newest survive.
    assert remaining == set(names[-2:])


def test_disabled_manager_refuses_create(workspace: Path) -> None:
    manager = _manager(workspace, enabled=False)
    with pytest.raises(Exception):
        manager.create()

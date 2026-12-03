"""Backup and restore for Nexus (Phase 12).

Captures the *durable state* of a Nexus install — the application database, the
memory database and the non-secret ``config`` directory — into a single,
timestamped archive under ``<root>/backups`` and restores it again on demand.

Design notes:

- Databases are copied with SQLite's online backup API rather than a raw file
  copy, so the snapshot is internally consistent even while the running
  application holds the database open in WAL mode.
- Every archived file is recorded in a ``manifest.json`` (size + SHA-256), and a
  restore verifies those checksums before overwriting anything.
- A restore first takes an automatic ``pre-restore`` safety backup, so an
  accidental restore of the wrong archive is itself recoverable.
- Only state (databases + config) is captured — not the potentially huge
  ``outputs``/``media`` trees — keeping archives small and fast to create.
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import sqlite3
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .errors import BackupError, BackupNotFoundError, BackupValidationError

ARCHIVE_SUFFIX = ".nexusbackup.zip"
MANIFEST_NAME = "manifest.json"
MANIFEST_VERSION = 1
_PAYLOAD_DIR = "payload"

logger = logging.getLogger("nexus.backup")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _slug(value: str) -> str:
    """Reduce a free-form label to a short, filesystem-safe token."""
    cleaned = "".join(
        ch if ch.isalnum() or ch in "-_" else "-" for ch in (value or "").strip().lower()
    )
    return cleaned.strip("-_")[:40]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _snapshot_sqlite(source: Path, dest: Path) -> None:
    """Write a consistent copy of *source* to *dest* using SQLite's backup API."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    source_conn = sqlite3.connect(str(source))
    try:
        dest_conn = sqlite3.connect(str(dest))
        try:
            source_conn.backup(dest_conn)
        finally:
            dest_conn.close()
    finally:
        source_conn.close()


@dataclass(frozen=True)
class BackupFile:
    """One archived file: its workspace-relative name, byte size and hash."""

    name: str
    size: int
    sha256: str

    def to_dict(self) -> dict[str, object]:
        return {"name": self.name, "size": self.size, "sha256": self.sha256}

    @classmethod
    def from_dict(cls, data: dict) -> "BackupFile":
        return cls(name=str(data["name"]), size=int(data["size"]), sha256=str(data["sha256"]))


@dataclass(frozen=True)
class BackupManifest:
    """The index stored inside every archive."""

    version: int
    app_version: str
    created_at: str
    label: str
    schema_version: int | None
    files: list[BackupFile]

    def to_dict(self) -> dict[str, object]:
        return {
            "version": self.version,
            "app_version": self.app_version,
            "created_at": self.created_at,
            "label": self.label,
            "schema_version": self.schema_version,
            "files": [f.to_dict() for f in self.files],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "BackupManifest":
        raw_files = data.get("files") or []
        return cls(
            version=int(data.get("version", MANIFEST_VERSION)),
            app_version=str(data.get("app_version", "")),
            created_at=str(data.get("created_at", "")),
            label=str(data.get("label", "")),
            schema_version=(
                int(data["schema_version"]) if data.get("schema_version") is not None else None
            ),
            files=[BackupFile.from_dict(item) for item in raw_files],
        )


@dataclass
class BackupManager:
    """Creates, inspects, restores and prunes Nexus backup archives."""

    workspace_root: Path
    backup_dir: Path
    db_path: Path
    memory_db_path: Path
    config_dir: Path
    app_version: str = "0.0.0"
    max_archives: int = 20
    enabled: bool = True
    logger: logging.Logger = field(default_factory=lambda: logging.getLogger("nexus.backup"))

    # -- public API -------------------------------------------------------
    def status(self) -> dict[str, object]:
        """Diagnostics for the backup subsystem."""
        archives = self.list()
        return {
            "enabled": self.enabled,
            "backup_dir": str(self.backup_dir),
            "count": len(archives),
            "max_archives": self.max_archives,
            "latest": archives[-1]["name"] if archives else None,
        }

    def create(self, *, label: str = "") -> dict[str, object]:
        """Build a new archive of the current durable state."""
        self._require_enabled()
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        token = _slug(label)
        stem = timestamp if not token else f"{timestamp}-{token}"
        archive = self.backup_dir / f"{stem}{ARCHIVE_SUFFIX}"
        counter = 1
        while archive.exists():
            archive = self.backup_dir / f"{stem}-{counter}{ARCHIVE_SUFFIX}"
            counter += 1

        files: list[BackupFile] = []
        with tempfile.TemporaryDirectory() as raw_tmp:
            staging = Path(raw_tmp)
            for relative, source in self._state_sources():
                if not source.exists():
                    continue
                if source.is_dir():
                    shutil.copytree(source, staging / relative)
                elif relative.startswith("database/"):
                    _snapshot_sqlite(source, staging / relative)
                else:
                    dest = staging / relative
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, dest)

            manifest = BackupManifest(
                version=MANIFEST_VERSION,
                app_version=self.app_version,
                created_at=_now(),
                label=label.strip(),
                schema_version=self._read_schema_version(),
                files=[],  # filled while writing the archive below
            )
            with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as archive_zip:
                for path in sorted(staging.rglob("*")):
                    if not path.is_file():
                        continue
                    relative = path.relative_to(staging).as_posix()
                    archive_zip.write(path, f"{_PAYLOAD_DIR}/{relative}")
                    files.append(
                        BackupFile(name=relative, size=path.stat().st_size, sha256=_sha256(path))
                    )
                manifest = BackupManifest(
                    version=manifest.version,
                    app_version=manifest.app_version,
                    created_at=manifest.created_at,
                    label=manifest.label,
                    schema_version=manifest.schema_version,
                    files=files,
                )
                archive_zip.writestr(MANIFEST_NAME, json.dumps(manifest.to_dict(), indent=2))

        self._prune()
        self.logger.info("Created backup %s (%d file(s))", archive.name, len(files))
        return self._describe(archive, manifest)

    def list(self) -> list[dict[str, object]]:
        """Return metadata for every readable archive (oldest first)."""
        if not self.backup_dir.exists():
            return []
        items: list[dict[str, object]] = []
        for path in sorted(self.backup_dir.glob(f"*{ARCHIVE_SUFFIX}")):
            try:
                manifest = self._read_manifest(path)
            except BackupError:
                items.append({"name": path.name, "size": path.stat().st_size, "error": "unreadable"})
                continue
            items.append(self._describe(path, manifest))
        return items

    def inspect(self, name: str) -> dict[str, object]:
        """Return full metadata (including the manifest) for one archive."""
        path = self._resolve(name)
        manifest = self._read_manifest(path)
        return {**self._describe(path, manifest), "manifest": manifest.to_dict()}

    def restore(self, name: str, *, confirm: bool = False) -> dict[str, object]:
        """Restore an archive over the live state (requires ``confirm=True``).

        A ``pre-restore`` safety backup of the current state is taken first, so
        the operation is reversible. Files are replaced on disk; the caller
        should restart the app afterwards because open database handles are not
        swapped out in-process.
        """
        if not confirm:
            raise BackupValidationError("Restoring a backup requires explicit confirmation.")
        path = self._resolve(name)
        manifest = self._read_manifest(path)

        with tempfile.TemporaryDirectory() as raw_tmp:
            staging = Path(raw_tmp)
            try:
                with zipfile.ZipFile(path) as archive_zip:
                    archive_zip.extractall(staging)
            except zipfile.BadZipFile as exc:
                raise BackupValidationError(f"Backup '{path.name}' is corrupt.") from exc

            payload = staging / _PAYLOAD_DIR
            if not payload.exists():
                raise BackupValidationError(f"Backup '{path.name}' has no payload.")

            for entry in manifest.files:
                candidate = payload / entry.name
                if not candidate.is_file():
                    raise BackupValidationError(f"Backup is missing '{entry.name}'.")
                if _sha256(candidate) != entry.sha256:
                    raise BackupValidationError(f"Checksum mismatch for '{entry.name}'.")

            safety = self.create(label="pre-restore")

            restored: list[str] = []
            for entry in manifest.files:
                source = payload / entry.name
                target = self.workspace_root / entry.name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
                restored.append(entry.name)

        self.logger.info("Restored backup %s (%d file(s))", path.name, len(restored))
        return {
            "restored": restored,
            "from": path.name,
            "safety_backup": safety["name"],
            "restart_required": True,
        }

    def delete(self, name: str, *, confirm: bool = False) -> dict[str, object]:
        """Delete one archive (requires ``confirm=True``)."""
        if not confirm:
            raise BackupValidationError("Deleting a backup requires explicit confirmation.")
        path = self._resolve(name)
        path.unlink()
        self.logger.info("Deleted backup %s", path.name)
        return {"deleted": path.name}

    # -- internals --------------------------------------------------------
    def _require_enabled(self) -> None:
        if not self.enabled:
            raise BackupError("Backups are disabled.")

    def _state_sources(self) -> list[tuple[str, Path]]:
        """The workspace-relative state that a backup captures."""
        return [
            ("database/nexus.sqlite3", Path(self.db_path)),
            ("database/memory.sqlite3", Path(self.memory_db_path)),
            ("config", Path(self.config_dir)),
        ]

    def _resolve(self, name: str) -> Path:
        """Map a user-supplied name to an archive inside the backup directory."""
        candidate = Path(name or "").name
        if not candidate:
            raise BackupValidationError("A backup name is required.")
        if not candidate.endswith(ARCHIVE_SUFFIX):
            candidate = f"{candidate}{ARCHIVE_SUFFIX}"
        root = self.backup_dir.resolve()
        path = (root / candidate).resolve()
        if path.parent != root:
            raise BackupValidationError(f"Invalid backup name '{name}'.")
        if not path.is_file():
            raise BackupNotFoundError(f"No backup named '{candidate}'.")
        return path

    def _read_manifest(self, path: Path) -> BackupManifest:
        try:
            with zipfile.ZipFile(path) as archive_zip:
                raw = archive_zip.read(MANIFEST_NAME)
        except (KeyError, zipfile.BadZipFile, OSError) as exc:
            raise BackupValidationError(
                f"Backup '{path.name}' is not a valid Nexus backup."
            ) from exc
        try:
            data = json.loads(raw)
        except ValueError as exc:
            raise BackupValidationError(f"Backup '{path.name}' has a malformed manifest.") from exc
        return BackupManifest.from_dict(data)

    def _describe(self, path: Path, manifest: BackupManifest) -> dict[str, object]:
        return {
            "name": path.name,
            "path": str(path),
            "size": path.stat().st_size,
            "created_at": manifest.created_at,
            "label": manifest.label,
            "app_version": manifest.app_version,
            "schema_version": manifest.schema_version,
            "file_count": len(manifest.files),
        }

    def _read_schema_version(self) -> int | None:
        db = Path(self.db_path)
        if not db.exists():
            return None
        try:
            connection = sqlite3.connect(str(db))
            try:
                row = connection.execute(
                    "SELECT value FROM app_meta WHERE key = 'schema_version'"
                ).fetchone()
                return int(row[0]) if row else None
            finally:
                connection.close()
        except (sqlite3.Error, ValueError):
            return None

    def _prune(self) -> None:
        """Keep only the newest ``max_archives`` archives."""
        if self.max_archives <= 0:
            return
        archives = sorted(self.backup_dir.glob(f"*{ARCHIVE_SUFFIX}"), key=lambda p: p.name)
        excess = len(archives) - self.max_archives
        for path in archives[: max(0, excess)]:
            try:
                path.unlink()
                self.logger.debug("Pruned old backup %s", path.name)
            except OSError:  # pragma: no cover - best effort
                self.logger.warning("Could not prune backup %s", path.name)

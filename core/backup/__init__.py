"""Backup & restore (Phase 12).

Captures Nexus' durable state — the application and memory databases plus the
non-secret ``config`` directory — into timestamped, checksummed archives and
restores them on demand. Archives live under ``<root>/backups`` and are pruned
to a configurable retention count.
"""

from __future__ import annotations

from .errors import BackupError, BackupNotFoundError, BackupValidationError
from .manager import (
    ARCHIVE_SUFFIX,
    MANIFEST_NAME,
    MANIFEST_VERSION,
    BackupFile,
    BackupManager,
    BackupManifest,
)

__all__ = [
    "BackupManager",
    "BackupManifest",
    "BackupFile",
    "BackupError",
    "BackupNotFoundError",
    "BackupValidationError",
    "ARCHIVE_SUFFIX",
    "MANIFEST_NAME",
    "MANIFEST_VERSION",
]

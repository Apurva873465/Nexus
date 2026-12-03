"""Error hierarchy for the backup & restore subsystem (Phase 12)."""

from __future__ import annotations


class BackupError(Exception):
    """Base class for every backup-subsystem failure."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class BackupNotFoundError(BackupError):
    """A requested backup archive does not exist."""


class BackupValidationError(BackupError):
    """A backup request or archive was malformed, or lacked confirmation."""

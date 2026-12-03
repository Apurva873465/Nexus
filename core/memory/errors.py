"""Error hierarchy for the memory & project-intelligence system (Phase 10)."""

from __future__ import annotations


class MemoryError(Exception):
    """Base class for every memory-subsystem failure."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class MemoryNotFoundError(MemoryError):
    """A requested memory item, project, task or preference does not exist."""


class MemoryValidationError(MemoryError):
    """Input for a memory operation was missing or malformed."""


class MemoryStoreError(MemoryError):
    """The underlying persistence layer failed."""

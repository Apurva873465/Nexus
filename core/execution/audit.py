"""Execution audit log (Phase 5).

Every tool invocation is recorded (arguments redacted) so the UI can show what
Nexus actually did. Bounded in memory; intended for recent-history display.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from collections import deque

from ..permissions.approvals import redact_arguments


@dataclass
class AuditEntry:
    tool: str
    ok: bool
    category: str = "general"
    level: str = "SAFE"
    run_id: str | None = None
    arguments: dict = field(default_factory=dict)
    denied: bool = False
    approval: str | None = None
    duration_ms: float | None = None
    error: str | None = None
    timestamp: float = field(default_factory=time.time)

    def summary(self) -> dict:
        return {
            "tool": self.tool,
            "ok": self.ok,
            "category": self.category,
            "level": self.level,
            "run_id": self.run_id,
            "arguments": redact_arguments(self.arguments),
            "denied": self.denied,
            "approval": self.approval,
            "duration_ms": self.duration_ms,
            "error": self.error,
            "timestamp": self.timestamp,
        }


class AuditLog:
    """A bounded, in-memory log of executed (and refused) operations."""

    def __init__(self, *, max_entries: int = 500, logger: logging.Logger | None = None) -> None:
        self._entries: deque[AuditEntry] = deque(maxlen=max_entries)
        self.logger = logger or logging.getLogger("nexus.execution.audit")

    def record(self, entry: AuditEntry) -> AuditEntry:
        self._entries.append(entry)
        self.logger.info(
            "audit: tool=%s ok=%s denied=%s approval=%s run=%s",
            entry.tool,
            entry.ok,
            entry.denied,
            entry.approval,
            entry.run_id,
        )
        return entry

    def recent(self, *, limit: int = 50, run_id: str | None = None) -> list[AuditEntry]:
        entries = list(self._entries)
        if run_id is not None:
            entries = [e for e in entries if e.run_id == run_id]
        return list(reversed(entries))[:limit]

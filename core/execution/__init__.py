"""Controlled execution engine (Phase 5).

Provides the pieces that give Nexus bounded, permissioned access to the
machine: the :class:`ExecutionEngine` (isolated worker processes with time and
output limits), the :class:`ProcessRegistry` (monitoring / cancellation), the
:class:`PersistentWorker` (long-lived browser/desktop drivers), the
:class:`ToolRunner` (validate -> approve -> run -> audit) and the
:class:`AuditLog`.
"""

from __future__ import annotations

from .audit import AuditEntry, AuditLog
from .engine import CommandResult, ExecutionEngine
from .limits import RunnerLimits
from .processes import ProcessKind, ProcessRegistry, ProcessStatus, TrackedProcess
from .runner import ToolCallOutcome, ToolRunner
from .runtime import ToolRuntime
from .workers import PersistentWorker, WorkerError

__all__ = [
    "AuditEntry",
    "AuditLog",
    "CommandResult",
    "ExecutionEngine",
    "RunnerLimits",
    "ProcessKind",
    "ProcessRegistry",
    "ProcessStatus",
    "TrackedProcess",
    "ToolCallOutcome",
    "ToolRunner",
    "ToolRuntime",
    "PersistentWorker",
    "WorkerError",
]

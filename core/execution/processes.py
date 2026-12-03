"""Process registry and monitoring (Phase 5).

Tracks every subprocess Nexus starts (shell commands, Python snippets, browser
and desktop workers) so they can be listed, inspected, time-limited and
terminated - including bulk cancellation of everything belonging to a run.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ProcessKind(str, Enum):
    COMMAND = "command"
    PYTHON = "python"
    BROWSER = "browser"
    DESKTOP = "desktop"


class ProcessStatus(str, Enum):
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"


@dataclass
class TrackedProcess:
    """A single worker process Nexus is (or was) running."""

    id: str
    kind: ProcessKind
    command: str
    run_id: str | None = None
    pid: int | None = None
    status: ProcessStatus = ProcessStatus.RUNNING
    exit_code: int | None = None
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    _handle: Any = field(default=None, repr=False, compare=False)

    @property
    def duration_ms(self) -> float:
        end = self.finished_at if self.finished_at is not None else time.time()
        return round((end - self.started_at) * 1000, 1)

    def summary(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind.value,
            "command": self.command,
            "run_id": self.run_id,
            "pid": self.pid,
            "status": self.status.value,
            "exit_code": self.exit_code,
            "duration_ms": self.duration_ms,
        }


class ProcessRegistry:
    """In-memory registry of running and recently finished processes."""

    def __init__(self, *, max_history: int = 200) -> None:
        self._processes: "dict[str, TrackedProcess]" = {}
        self._order: list[str] = []
        self.max_history = max_history

    # -- lifecycle --------------------------------------------------------
    def start(
        self,
        *,
        kind: ProcessKind,
        command: str,
        run_id: str | None = None,
        pid: int | None = None,
        handle: Any = None,
    ) -> TrackedProcess:
        record = TrackedProcess(
            id=uuid.uuid4().hex[:12],
            kind=kind,
            command=command,
            run_id=run_id,
            pid=pid,
            _handle=handle,
        )
        self._processes[record.id] = record
        self._order.append(record.id)
        self._trim()
        return record

    def attach(self, record_id: str, *, pid: int | None = None) -> None:
        record = self._processes.get(record_id)
        if record is not None and pid is not None:
            record.pid = pid

    def finish(
        self,
        record_id: str,
        *,
        status: ProcessStatus,
        exit_code: int | None = None,
    ) -> None:
        record = self._processes.get(record_id)
        if record is None:
            return
        record.status = status
        record.exit_code = exit_code
        record.finished_at = time.time()
        record._handle = None

    # -- introspection ----------------------------------------------------
    def get(self, record_id: str) -> TrackedProcess | None:
        return self._processes.get(record_id)

    def list(
        self,
        *,
        run_id: str | None = None,
        active_only: bool = False,
    ) -> list[TrackedProcess]:
        records = [self._processes[pid] for pid in self._order if pid in self._processes]
        if run_id is not None:
            records = [r for r in records if r.run_id == run_id]
        if active_only:
            records = [r for r in records if r.status is ProcessStatus.RUNNING]
        return list(reversed(records))

    def active(self) -> list[TrackedProcess]:
        return self.list(active_only=True)

    def count_active(self) -> int:
        return sum(
            1 for r in self._processes.values() if r.status is ProcessStatus.RUNNING
        )

    # -- control ----------------------------------------------------------
    async def terminate(self, record_id: str, *, force: bool = True) -> bool:
        """Terminate a running process. Returns True if something was killed."""
        record = self._processes.get(record_id)
        if record is None or record.status is not ProcessStatus.RUNNING:
            return False
        handle = record._handle
        if handle is not None:
            with contextlib.suppress(ProcessLookupError, OSError):
                handle.kill() if force else handle.terminate()
            with contextlib.suppress(OSError, asyncio.CancelledError):
                await handle.wait()
        self.finish(record_id, status=ProcessStatus.CANCELLED, exit_code=record.exit_code)
        return True

    async def terminate_run(self, run_id: str) -> int:
        """Terminate every running process belonging to *run_id*."""
        killed = 0
        for record in self.list(run_id=run_id, active_only=True):
            if await self.terminate(record.id):
                killed += 1
        return killed

    def _trim(self) -> None:
        while len(self._order) > self.max_history:
            oldest = self._order.pop(0)
            record = self._processes.get(oldest)
            if record is not None and record.status is ProcessStatus.RUNNING:
                # Never drop a live process from tracking.
                self._order.append(oldest)
                break
            self._processes.pop(oldest, None)


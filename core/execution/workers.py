"""Persistent worker processes (Phase 5).

Browser and desktop automation need a long-lived process that owns an
expensive resource (a Chromium instance / the GUI control session). A
:class:`PersistentWorker` starts such a process and talks to it over a simple
newline-delimited JSON protocol::

    -> {"id": 1, "action": "navigate", "params": {"url": "..."}}
    <- {"id": 1, "ok": true, "result": {...}}

Workers are registered in the :class:`ProcessRegistry`, killed on request
timeouts, and restarted transparently if they die.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from typing import Any

from .engine import ExecutionEngine
from .processes import ProcessKind, ProcessRegistry, ProcessStatus


class WorkerError(Exception):
    """Raised when a worker request fails or the worker dies."""


class PersistentWorker:
    """A long-lived JSON-line worker process."""

    def __init__(
        self,
        *,
        module: str,
        kind: ProcessKind,
        engine: ExecutionEngine,
        processes: ProcessRegistry,
        timeout: float = 30.0,
        extra_env: dict[str, str] | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.module = module
        self.kind = kind
        self.engine = engine
        self.processes = processes
        self.timeout = timeout
        self.extra_env = dict(extra_env or {})
        self.logger = logger or logging.getLogger(f"nexus.worker.{kind.value}")
        self._proc: asyncio.subprocess.Process | None = None
        self._record_id: str | None = None
        self._counter = 0
        self._lock = asyncio.Lock()
        self._stderr_task: asyncio.Task | None = None

    # -- lifecycle --------------------------------------------------------
    @property
    def alive(self) -> bool:
        return self._proc is not None and self._proc.returncode is None

    async def start(self) -> None:
        if self.alive:
            return
        proc = await self.engine.spawn_worker(self.module, extra_env=self.extra_env)
        self._proc = proc
        record = self.processes.start(
            kind=self.kind,
            command=f"worker:{self.module}",
            pid=proc.pid,
            handle=proc,
        )
        self._record_id = record.id
        self._stderr_task = asyncio.create_task(self._drain_stderr(proc))
        self.logger.info("worker %s started (pid=%s)", self.module, proc.pid)

    async def stop(self) -> None:
        proc, self._proc = self._proc, None
        if self._stderr_task is not None:
            self._stderr_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._stderr_task
            self._stderr_task = None
        if proc is not None:
            with contextlib.suppress(ProcessLookupError, OSError):
                if proc.stdin is not None:
                    proc.stdin.close()
            with contextlib.suppress(ProcessLookupError, OSError):
                proc.kill()
            with contextlib.suppress(OSError, asyncio.CancelledError):
                await proc.wait()
        if self._record_id is not None:
            self.processes.finish(self._record_id, status=ProcessStatus.DONE)
            self._record_id = None

    # -- requests ---------------------------------------------------------
    async def request(
        self, action: str, params: dict | None = None, *, timeout: float | None = None
    ) -> dict:
        """Send one request and return its result, restarting workers as needed."""
        async with self._lock:
            try:
                return await self._do_request(action, params or {}, timeout or self.timeout)
            except (WorkerError, asyncio.TimeoutError):
                self.logger.warning("worker %s failed; restarting", self.module)
                await self.stop()
                await self.start()
                return await self._do_request(action, params or {}, timeout or self.timeout)

    async def _do_request(self, action: str, params: dict, timeout: float) -> dict:
        await self.start()
        assert self._proc is not None and self._proc.stdin is not None
        assert self._proc.stdout is not None
        self._counter += 1
        request_id = self._counter
        payload = json.dumps({"id": request_id, "action": action, "params": params})
        try:
            self._proc.stdin.write(payload.encode("utf-8") + b"\n")
            await self._proc.stdin.drain()
        except (BrokenPipeError, ConnectionResetError, OSError) as exc:
            raise WorkerError(f"worker stdin closed: {exc}") from exc

        deadline = asyncio.get_running_loop().time() + timeout
        while True:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                raise asyncio.TimeoutError()
            try:
                line = await asyncio.wait_for(self._proc.stdout.readline(), remaining)
            except (asyncio.TimeoutError, TimeoutError):
                raise asyncio.TimeoutError() from None
            if not line:
                raise WorkerError("worker exited unexpectedly")
            try:
                message = json.loads(line.decode("utf-8"))
            except ValueError:
                self.logger.debug("worker emitted non-JSON line: %r", line[:200])
                continue
            if message.get("id") != request_id:
                continue
            if not message.get("ok", False):
                raise WorkerError(message.get("error") or "worker reported failure")
            return message.get("result") or {}

    async def _drain_stderr(self, proc: asyncio.subprocess.Process) -> None:
        if proc.stderr is None:
            return
        try:
            while True:
                line = await proc.stderr.readline()
                if not line:
                    break
                self.logger.debug("worker stderr: %s", line.decode("utf-8", "replace").strip())
        except asyncio.CancelledError:  # pragma: no cover - shutdown
            raise
        except Exception:  # noqa: BLE001
            self.logger.debug("worker stderr drain ended", exc_info=True)

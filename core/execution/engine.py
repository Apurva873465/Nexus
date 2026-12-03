"""The controlled execution engine (Phase 5).

Runs *isolated worker processes* for tool calls that touch the machine (shell
commands, Python snippets, browser/desktop drivers). It enforces time and
output limits, tracks every process in a :class:`ProcessRegistry` for
monitoring, and supports cooperative cancellation by killing the process.

All output is captured and bounded; the engine never streams unbounded output
into memory.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from ..tools.errors import ToolExecutionError
from .limits import RunnerLimits
from .processes import ProcessKind, ProcessRegistry, ProcessStatus

_WINDOWS = os.name == "nt"
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if _WINDOWS else 0
_READ_CHUNK = 4096


@dataclass
class CommandResult:
    """The captured outcome of a worker process."""

    ok: bool
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False
    truncated: bool = False
    duration_ms: float = 0.0
    error: str | None = None

    def as_text(self) -> str:
        parts = [f"exit_code={self.exit_code}"]
        if self.timed_out:
            parts.append("TIMED OUT")
        body = self.stdout.strip()
        if self.stderr.strip():
            body = f"{body}\n[stderr]\n{self.stderr.strip()}" if body else self.stderr.strip()
        if self.truncated:
            body = f"{body}\n...[output truncated]"
        return f"{' '.join(parts)}\n{body}".strip()


async def _pump(stream: asyncio.StreamReader | None, cap: int) -> tuple[str, bool]:
    """Read a stream into memory, stopping at *cap* bytes."""
    if stream is None:
        return "", False
    chunks: list[bytes] = []
    total = 0
    truncated = False
    while True:
        chunk = await stream.read(_READ_CHUNK)
        if not chunk:
            break
        if total + len(chunk) > cap:
            chunk = chunk[: cap - total]
            truncated = True
        chunks.append(chunk)
        total += len(chunk)
        if truncated:
            break
    return b"".join(chunks).decode("utf-8", errors="replace"), truncated


class ExecutionEngine:
    """Spawns and supervises worker processes."""

    def __init__(
        self,
        *,
        workspace_root: Path | str,
        processes: ProcessRegistry | None = None,
        limits: RunnerLimits | None = None,
        python_executable: str | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.processes = processes or ProcessRegistry()
        self.limits = limits or RunnerLimits()
        self.python_executable = python_executable or sys.executable
        self.logger = logger or logging.getLogger("nexus.execution")

    # -- public API -------------------------------------------------------
    async def run_command(
        self,
        command: str,
        *,
        cwd: str | Path | None = None,
        run_id: str | None = None,
        timeout: float | None = None,
    ) -> CommandResult:
        """Run a shell command in an isolated subprocess."""
        if not command.strip():
            raise ToolExecutionError("Command must not be empty.")
        return await self._run(
            kind=ProcessKind.COMMAND,
            command=command,
            argv=None,
            cwd=cwd,
            run_id=run_id,
            timeout=timeout if timeout is not None else self.limits.command_timeout,
        )

    async def run_python(
        self,
        code: str,
        *,
        argv: list[str] | None = None,
        cwd: str | Path | None = None,
        run_id: str | None = None,
        timeout: float | None = None,
    ) -> CommandResult:
        """Run a Python snippet in an isolated subprocess with the project Python."""
        if not code.strip():
            raise ToolExecutionError("Python code must not be empty.")
        args = [self.python_executable, "-I", "-c", code, *(argv or [])]
        return await self._run(
            kind=ProcessKind.PYTHON,
            command=f"python -c <{len(code)} chars>",
            argv=args,
            cwd=cwd,
            run_id=run_id,
            timeout=timeout if timeout is not None else self.limits.python_timeout,
        )

    async def spawn_worker(
        self,
        module: str,
        *,
        run_id: str | None = None,
        extra_env: dict[str, str] | None = None,
    ) -> asyncio.subprocess.Process:
        """Start a long-lived worker process (used by browser/desktop workers)."""
        if self.processes.count_active() >= self.limits.max_processes:
            raise ToolExecutionError("Too many worker processes are already running.")
        env = self._environment()
        if extra_env:
            env.update(extra_env)
        proc = await asyncio.create_subprocess_exec(
            self.python_executable,
            "-m",
            module,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(self.workspace_root),
            env=env,
            creationflags=_CREATE_NO_WINDOW,
        )
        return proc

    # -- internals --------------------------------------------------------
    async def _run(
        self,
        *,
        kind: ProcessKind,
        command: str,
        argv: list[str] | None,
        cwd: str | Path | None,
        run_id: str | None,
        timeout: float,
    ) -> CommandResult:
        if self.processes.count_active() >= self.limits.max_processes:
            raise ToolExecutionError(
                f"Too many processes are already running (limit {self.limits.max_processes})."
            )
        workdir = Path(cwd).resolve() if cwd else self.workspace_root
        started = time.perf_counter()
        env = self._environment()

        if argv is not None:
            proc = await asyncio.create_subprocess_exec(
                *argv,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(workdir),
                env=env,
                creationflags=_CREATE_NO_WINDOW,
            )
        else:
            proc = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(workdir),
                env=env,
                creationflags=_CREATE_NO_WINDOW,
            )

        record = self.processes.start(
            kind=kind, command=command, run_id=run_id, pid=proc.pid, handle=proc
        )
        cap = self.limits.max_output_bytes
        out_task = asyncio.create_task(_pump(proc.stdout, cap))
        err_task = asyncio.create_task(_pump(proc.stderr, cap))
        timed_out = False
        try:
            try:
                await asyncio.wait_for(proc.wait(), timeout=timeout)
            except (asyncio.TimeoutError, TimeoutError):
                timed_out = True
                with contextlib.suppress(ProcessLookupError, OSError):
                    proc.kill()
                with contextlib.suppress(OSError):
                    await proc.wait()
        except asyncio.CancelledError:
            with contextlib.suppress(ProcessLookupError, OSError):
                proc.kill()
            with contextlib.suppress(OSError, asyncio.CancelledError):
                await proc.wait()
            self.processes.finish(
                record.id, status=ProcessStatus.CANCELLED, exit_code=proc.returncode
            )
            raise

        stdout, out_trunc = await out_task
        stderr, err_trunc = await err_task
        exit_code = proc.returncode

        if timed_out:
            status = ProcessStatus.TIMED_OUT
        elif exit_code == 0:
            status = ProcessStatus.DONE
        else:
            status = ProcessStatus.FAILED
        self.processes.finish(record.id, status=status, exit_code=exit_code)

        duration = round((time.perf_counter() - started) * 1000, 1)
        self.logger.info(
            "process %s (%s) finished: status=%s exit=%s in %sms",
            record.id,
            kind.value,
            status.value,
            exit_code,
            duration,
        )
        if timed_out:
            return CommandResult(
                ok=False,
                exit_code=exit_code,
                stdout=stdout,
                stderr=stderr,
                timed_out=True,
                truncated=out_trunc or err_trunc,
                duration_ms=duration,
                error=f"Process exceeded the {timeout:g}s time limit and was terminated.",
            )
        return CommandResult(
            ok=exit_code == 0,
            exit_code=exit_code,
            stdout=stdout,
            stderr=stderr,
            truncated=out_trunc or err_trunc,
            duration_ms=duration,
            error=None if exit_code == 0 else f"Process exited with code {exit_code}.",
        )

    def _environment(self) -> dict[str, str]:
        env = dict(os.environ)
        env.setdefault("PYTHONIOENCODING", "utf-8")
        env.setdefault("PYTHONUTF8", "1")
        return env

    async def close(self) -> None:
        """Terminate every process this engine started (shutdown)."""
        for record in self.processes.list(active_only=True):
            with contextlib.suppress(Exception):
                await self.processes.terminate(record.id)

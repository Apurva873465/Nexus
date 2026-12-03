"""FFmpeg / ffprobe integration for the Nexus media studio (Phase 6).

A thin, dependency-free wrapper around the local FFmpeg install. All calls go
through :class:`FFmpegClient`, which locates the binaries, runs them in an
isolated subprocess with ``-nostdin``/``-hide_banner``, bounds the captured
output, and can stream encoder progress for long renders.

Nothing here shells out through a string: arguments are always passed as an
argv list, so paths and user text can never be interpreted by a shell.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Awaitable, Callable

from .errors import FFmpegError, FFmpegNotFoundError

_WINDOWS = os.name == "nt"
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if _WINDOWS else 0
_READ_CHUNK = 8192

ProgressCallback = Callable[[float, float | None], Awaitable[None] | None]

# Common per-user install locations checked when ffmpeg is not on PATH.
_COMMON_DIRS = (
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "ffmpeg" / "bin",
    Path("C:/ffmpeg/bin"),
    Path("C:/Program Files/ffmpeg/bin"),
)


def _which(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    exe = f"{name}.exe" if _WINDOWS else name
    for directory in _COMMON_DIRS:
        candidate = directory / exe
        if candidate.exists():
            return str(candidate)
    return None


@dataclass
class ProcessResult:
    """The captured outcome of one FFmpeg/ffprobe invocation."""

    ok: bool
    exit_code: int | None
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False
    duration_s: float = 0.0
    error: str | None = None

    def tail(self, limit: int = 4000) -> str:
        """The last *limit* characters of stderr (FFmpeg logs there)."""
        return self.stderr[-limit:]


def escape_filter_path(path: Path | str) -> str:
    """Escape a filesystem path for use inside an FFmpeg filter argument.

    FFmpeg's filter parser treats ``:`` and ``'`` specially, which bites on
    Windows drive letters. Forward slashes + escaping the colon is the
    portable form used by the ``subtitles`` / ``mov_text`` filters.
    """
    text = str(path).replace("\\", "/")
    text = text.replace("'", r"\'")
    text = text.replace(":", r"\:")
    return text


class FFmpegClient:
    """Locate and invoke the local FFmpeg/ffprobe binaries."""

    def __init__(
        self,
        *,
        ffmpeg_path: str | None = None,
        ffprobe_path: str | None = None,
    ) -> None:
        self._ffmpeg = ffmpeg_path or _which("ffmpeg")
        self._ffprobe = ffprobe_path or _which("ffprobe")
        self._version: str | None = None

    # -- discovery --------------------------------------------------------
    @property
    def ffmpeg(self) -> str:
        if not self._ffmpeg:
            raise FFmpegNotFoundError(
                "FFmpeg was not found. Install it and ensure 'ffmpeg' is on PATH."
            )
        return self._ffmpeg

    @property
    def ffprobe(self) -> str:
        if not self._ffprobe:
            raise FFmpegNotFoundError(
                "ffprobe was not found. Install FFmpeg and ensure 'ffprobe' is on PATH."
            )
        return self._ffprobe

    @property
    def available(self) -> bool:
        return bool(self._ffmpeg and self._ffprobe)

    def status(self) -> dict[str, object]:
        """Availability summary for health checks."""
        return {
            "available": self.available,
            "ffmpeg": self._ffmpeg,
            "ffprobe": self._ffprobe,
            "version": self.version() if self.available else None,
        }

    def version(self) -> str | None:
        """The FFmpeg version banner (first line), cached."""
        if self._version is not None:
            return self._version
        if not self._ffmpeg:
            return None
        try:
            completed = subprocess.run(
                [self._ffmpeg, "-version"],
                capture_output=True,
                text=True,
                timeout=10,
                creationflags=_CREATE_NO_WINDOW,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        text = completed.stdout or ""
        match = re.search(r"ffmpeg version (\S+)", text)
        if match:
            self._version = match.group(1)
        elif text:
            self._version = text.splitlines()[0]
        return self._version

    # -- execution --------------------------------------------------------
    async def run(
        self,
        args: list[str],
        *,
        timeout: float | None = None,
        tool: str = "ffmpeg",
    ) -> ProcessResult:
        """Run ``<tool> <args...>`` and capture stdout/stderr."""
        if tool == "ffprobe":
            # ffprobe has no ``-nostdin``; ``-hide_banner`` is supported.
            argv = [self.ffprobe, "-hide_banner", *args]
        else:
            argv = [self.ffmpeg, "-hide_banner", "-nostdin", *args]
        return await self._spawn(argv, timeout=timeout)

    async def run_with_progress(
        self,
        args: list[str],
        *,
        duration: float | None = None,
        on_progress: ProgressCallback | None = None,
        timeout: float | None = None,
    ) -> ProcessResult:
        """Run ffmpeg with ``-progress pipe:1`` and report fractional progress.

        ``on_progress(seconds_done, duration)`` is awaited after each progress
        block FFmpeg emits; ``duration`` may be ``None`` when unknown.
        """
        argv = [
            self.ffmpeg,
            "-hide_banner",
            "-nostdin",
            "-progress",
            "pipe:1",
            "-nostats",
            *args,
        ]
        process = await asyncio.create_subprocess_exec(
            *argv,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            creationflags=_CREATE_NO_WINDOW,
        )
        started = time.perf_counter()
        stderr_chunks: list[str] = []

        async def _drain_stderr() -> None:
            assert process.stderr is not None
            while True:
                chunk = await process.stderr.read(_READ_CHUNK)
                if not chunk:
                    break
                stderr_chunks.append(chunk.decode("utf-8", errors="replace"))

        stderr_task = asyncio.create_task(_drain_stderr())
        timed_out = False
        seconds_done = 0.0
        try:
            assert process.stdout is not None
            while True:
                line = await process.stdout.readline()
                if not line:
                    break
                key, _, value = line.decode("utf-8", errors="replace").strip().partition("=")
                if key in {"out_time_ms", "out_time_us"}:
                    with contextlib.suppress(ValueError):
                        seconds_done = int(value) / 1_000_000
                elif key == "out_time":
                    match = re.match(r"(\d+):(\d+):(\d+\.?\d*)", value or "")
                    if match:
                        h, m, s = match.groups()
                        seconds_done = int(h) * 3600 + int(m) * 60 + float(s)
                if key in {"out_time_ms", "out_time_us", "out_time"} and on_progress:
                    result = on_progress(seconds_done, duration)
                    if asyncio.iscoroutine(result):
                        await result
            try:
                await asyncio.wait_for(process.wait(), timeout=timeout)
            except (asyncio.TimeoutError, TimeoutError):
                timed_out = True
                with contextlib.suppress(ProcessLookupError, OSError):
                    process.kill()
                with contextlib.suppress(OSError):
                    await process.wait()
        finally:
            with contextlib.suppress(asyncio.CancelledError):
                await stderr_task

        stderr = "".join(stderr_chunks)
        duration_s = round(time.perf_counter() - started, 2)
        ok = (not timed_out) and process.returncode == 0
        error = None
        if timed_out:
            error = f"ffmpeg exceeded the {timeout:g}s time limit and was stopped."
        elif process.returncode != 0:
            error = f"ffmpeg exited with code {process.returncode}."
        return ProcessResult(
            ok=ok,
            exit_code=process.returncode,
            stdout="",
            stderr=stderr,
            timed_out=timed_out,
            duration_s=duration_s,
            error=error,
        )

    async def _spawn(self, argv: list[str], *, timeout: float | None) -> ProcessResult:
        started = time.perf_counter()
        process = await asyncio.create_subprocess_exec(
            *argv,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            creationflags=_CREATE_NO_WINDOW,
        )
        timed_out = False
        try:
            stdout_b, stderr_b = await asyncio.wait_for(process.communicate(), timeout=timeout)
        except (asyncio.TimeoutError, TimeoutError):
            timed_out = True
            with contextlib.suppress(ProcessLookupError, OSError):
                process.kill()
            with contextlib.suppress(OSError):
                stdout_b, stderr_b = await process.communicate()
        duration_s = round(time.perf_counter() - started, 2)
        stdout = stdout_b.decode("utf-8", errors="replace") if stdout_b else ""
        stderr = stderr_b.decode("utf-8", errors="replace") if stderr_b else ""
        ok = (not timed_out) and process.returncode == 0
        error = None
        if timed_out:
            error = f"process exceeded the {timeout:g}s time limit and was stopped."
        elif process.returncode != 0:
            error = f"process exited with code {process.returncode}."
        return ProcessResult(
            ok=ok,
            exit_code=process.returncode,
            stdout=stdout,
            stderr=stderr,
            timed_out=timed_out,
            duration_s=duration_s,
            error=error,
        )

    async def ensure_ok(self, args: list[str], *, timeout: float | None = None) -> ProcessResult:
        """Run ffmpeg and raise :class:`FFmpegError` when it fails."""
        result = await self.run(args, timeout=timeout)
        if not result.ok:
            raise FFmpegError(
                result.error or "FFmpeg failed.",
                command=" ".join(args),
                stderr=result.tail(),
            )
        return result

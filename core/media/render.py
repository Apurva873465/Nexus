"""Render job management with live progress (Phase 6).

:class:`RenderManager` runs encodes in the background, tracks a
:class:`~core.media.schemas.RenderJob` per submission, and exposes progress,
status and cancellation. Long FFmpeg encodes report progress through the
``-progress`` pipe, which is translated into a fractional ``progress`` value.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
import uuid
from collections import OrderedDict
from pathlib import Path
from typing import Awaitable, Callable

from .schemas import RenderJob, RenderStatus

RenderWork = Callable[[Callable[[float, float | None], Awaitable[None] | None]], Awaitable[Path]]


class RenderManager:
    """Tracks background render jobs and their progress."""

    def __init__(self, *, max_history: int = 50, logger: logging.Logger | None = None) -> None:
        self._jobs: "OrderedDict[str, RenderJob]" = OrderedDict()
        self._tasks: dict[str, asyncio.Task] = {}
        self._max_history = max_history
        self.logger = logger or logging.getLogger("nexus.media.render")

    # -- API --------------------------------------------------------------
    def submit(
        self,
        work: RenderWork,
        *,
        label: str,
        output: str,
        duration: float | None = None,
    ) -> RenderJob:
        """Queue a render and return its job record immediately."""
        job = RenderJob(
            id=uuid.uuid4().hex,
            label=label,
            output=output,
            status=RenderStatus.QUEUED,
            duration=duration,
        )
        self._jobs[job.id] = job
        self._trim_history()
        self._tasks[job.id] = asyncio.create_task(self._run(job, work))
        return job

    async def wait(self, job_id: str, *, timeout: float | None = None) -> RenderJob:
        """Await a job's completion (used by tests and synchronous callers)."""
        task = self._tasks.get(job_id)
        if task is not None:
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.wait_for(asyncio.shield(task), timeout=timeout)
        return self.get(job_id)

    def get(self, job_id: str) -> RenderJob:
        job = self._jobs.get(job_id)
        if job is None:
            raise KeyError(f"No render job with id '{job_id}'.")
        return job

    def has(self, job_id: str) -> bool:
        return job_id in self._jobs

    def list(self, *, active_only: bool = False) -> list[RenderJob]:
        jobs = list(self._jobs.values())
        if active_only:
            jobs = [j for j in jobs if j.status in {RenderStatus.QUEUED, RenderStatus.RUNNING}]
        return jobs

    def cancel(self, job_id: str) -> bool:
        """Cancel a queued/running job. Returns True when it was cancelled."""
        job = self._jobs.get(job_id)
        if job is None:
            raise KeyError(f"No render job with id '{job_id}'.")
        task = self._tasks.get(job_id)
        if task is None or task.done():
            return False
        task.cancel()
        job.status = RenderStatus.CANCELLED
        job.finished_at = time.time()
        return True

    # -- internals --------------------------------------------------------
    async def _run(self, job: RenderJob, work: RenderWork) -> None:
        job.status = RenderStatus.RUNNING
        job.started_at = time.time()
        started = time.perf_counter()

        async def on_progress(seconds: float, duration: float | None) -> None:
            total = duration or job.duration
            if total and total > 0:
                job.progress = max(0.0, min(0.999, seconds / total))

        try:
            path = await work(on_progress)
        except asyncio.CancelledError:
            job.status = RenderStatus.CANCELLED
            job.finished_at = time.time()
            raise
        except Exception as exc:  # noqa: BLE001 - a failed render must not crash the server
            job.status = RenderStatus.FAILED
            job.error = str(exc)
            job.finished_at = time.time()
            job.duration_s = round(time.perf_counter() - started, 2)
            self.logger.warning("render %s failed: %s", job.id, exc)
        else:
            job.status = RenderStatus.DONE
            job.progress = 1.0
            job.output = str(path) if path else job.output
            job.finished_at = time.time()
            job.duration_s = round(time.perf_counter() - started, 2)
            self.logger.info("render %s finished in %ss", job.id, job.duration_s)
        finally:
            self._tasks.pop(job.id, None)

    def _trim_history(self) -> None:
        finished = [
            jid
            for jid, job in self._jobs.items()
            if job.status in {RenderStatus.DONE, RenderStatus.FAILED, RenderStatus.CANCELLED}
        ]
        while len(finished) > self._max_history:
            self._jobs.pop(finished.pop(0), None)

    def summary(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for job in self._jobs.values():
            counts[job.status.value] = counts.get(job.status.value, 0) + 1
        return counts

    async def close(self) -> None:
        for task in list(self._tasks.values()):
            task.cancel()
        for task in list(self._tasks.values()):
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        self._tasks.clear()

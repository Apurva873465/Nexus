"""Background jobs and long-running task management (Phase 13).

:class:`JobManager` runs coroutines as tracked background tasks, exposing live
status, progress and cancellation. :class:`JobStore` persists job records to a
JSON file so the history survives restarts.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import uuid
from pathlib import Path
from typing import Awaitable, Callable

from .schemas import JobRecord, JobStatus

# factory(progress) -> result dict
JobFactory = Callable[[Callable[[str], None]], Awaitable[dict]]


def _now() -> str:
    from .schemas import _now as _schema_now

    return _schema_now()


class JobStore:
    """A tiny atomically-written JSON store for job records."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    def load(self) -> list[JobRecord]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        records: list[JobRecord] = []
        for item in raw if isinstance(raw, list) else []:
            try:
                records.append(JobRecord.model_validate(item))
            except Exception:  # noqa: BLE001 - skip corrupt entries
                continue
        return records

    def save(self, records: list[JobRecord]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(
            [record.model_dump(mode="json") for record in records], indent=2
        )
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, self.path)


class JobManager:
    """Track and run background jobs."""

    def __init__(
        self,
        store: JobStore | None = None,
        *,
        logger: logging.Logger | None = None,
        max_jobs: int = 100,
        max_progress: int = 100,
    ) -> None:
        self.store = store
        self.logger = logger or logging.getLogger("nexus.autonomy.jobs")
        self.max_jobs = max(1, int(max_jobs))
        self.max_progress = max(1, int(max_progress))
        self._tasks: dict[str, asyncio.Task] = {}
        self._records: dict[str, JobRecord] = {}
        if store is not None:
            for record in store.load():
                self._records[record.id] = record

    # -- queries ----------------------------------------------------------
    def get(self, job_id: str) -> JobRecord | None:
        return self._records.get(job_id)

    def list(self) -> list[JobRecord]:
        return sorted(self._records.values(), key=lambda r: r.created_at, reverse=True)

    def active(self) -> list[JobRecord]:
        return [r for r in self._records.values() if r.status in (JobStatus.QUEUED, JobStatus.RUNNING)]

    # -- mutation ---------------------------------------------------------
    def submit(
        self,
        factory: JobFactory,
        *,
        kind: str,
        label: str = "",
        schedule_id: str | None = None,
    ) -> JobRecord:
        """Schedule *factory* as a background job and return its record."""
        job_id = uuid.uuid4().hex
        record = JobRecord(id=job_id, kind=kind, label=label, schedule_id=schedule_id)
        self._records[job_id] = record
        self._persist()
        self._tasks[job_id] = asyncio.ensure_future(self._run(job_id, factory))
        self._prune()
        return record

    def cancel(self, job_id: str) -> bool:
        task = self._tasks.get(job_id)
        record = self._records.get(job_id)
        if task is None or task.done():
            return False
        task.cancel()
        if record is not None:
            record.status = JobStatus.CANCELLED
            record.finished_at = _now()
        return True

    def delete(self, job_id: str) -> bool:
        if job_id in self._tasks and not self._tasks[job_id].done():
            return False
        removed = self._records.pop(job_id, None) is not None
        if removed:
            self._persist()
        return removed

    async def wait(self, job_id: str) -> JobRecord | None:
        """Await completion of *job_id* and return the final record."""
        task = self._tasks.get(job_id)
        if task is not None:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        return self._records.get(job_id)

    async def shutdown(self) -> None:
        """Cancel and await all in-flight jobs (called on app shutdown)."""
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        self._tasks.clear()

    # -- internals --------------------------------------------------------
    async def _run(self, job_id: str, factory: JobFactory) -> None:
        record = self._records[job_id]
        record.status = JobStatus.RUNNING
        record.started_at = _now()
        self._persist()

        def progress(message: str) -> None:
            record.progress.append(message)
            if len(record.progress) > self.max_progress:
                del record.progress[: len(record.progress) - self.max_progress]
            self._persist()

        try:
            result = await factory(progress)
            record.result = result
            record.status = JobStatus.COMPLETED
        except asyncio.CancelledError:
            record.status = JobStatus.CANCELLED
        except Exception as exc:  # noqa: BLE001 - a failed job must not crash the app
            self.logger.warning("Job %s failed: %s", job_id, exc)
            record.error = str(exc)
            record.status = JobStatus.FAILED
        finally:
            record.finished_at = _now()
            self._tasks.pop(job_id, None)
            self._persist()

    def _prune(self) -> None:
        if len(self._records) <= self.max_jobs:
            return
        terminal = [
            r
            for r in sorted(self._records.values(), key=lambda r: r.created_at)
            if r.status not in (JobStatus.QUEUED, JobStatus.RUNNING)
        ]
        for record in terminal:
            if len(self._records) <= self.max_jobs:
                break
            self._records.pop(record.id, None)
        self._persist()

    def _persist(self) -> None:
        if self.store is not None:
            self.store.save(self.list())

"""Scheduled workflows (Phase 13).

:class:`WorkflowScheduler` keeps a persisted list of recurring workflow
triggers and, while running, submits due runs to the :class:`JobManager` on a
fixed tick. It is entirely opt-in: the loop only runs while started.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Awaitable, Callable

from .jobs import JobManager
from .schemas import ScheduleEntry

# runner(workflow_id, progress) -> result dict
WorkflowRunnerFn = Callable[[str, Callable[[str], None]], Awaitable[dict]]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.isoformat()


class ScheduleStore:
    """Atomically-written JSON store for schedule entries."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    def load(self) -> list[ScheduleEntry]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        entries: list[ScheduleEntry] = []
        for item in raw if isinstance(raw, list) else []:
            try:
                entries.append(ScheduleEntry.model_validate(item))
            except Exception:  # noqa: BLE001 - skip corrupt entries
                continue
        return entries

    def save(self, entries: list[ScheduleEntry]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps([e.model_dump(mode="json") for e in entries], indent=2)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, self.path)


class WorkflowScheduler:
    """Trigger workflows on a recurring interval."""

    def __init__(
        self,
        jobs: JobManager,
        runner: WorkflowRunnerFn,
        *,
        store: ScheduleStore | None = None,
        tick_seconds: float = 5.0,
        logger: logging.Logger | None = None,
    ) -> None:
        self.jobs = jobs
        self.runner = runner
        self.store = store
        self.tick_seconds = max(0.5, float(tick_seconds))
        self.logger = logger or logging.getLogger("nexus.autonomy.scheduler")
        self._entries: dict[str, ScheduleEntry] = {}
        self._task: asyncio.Task | None = None
        self._running = False
        if store is not None:
            for entry in store.load():
                self._entries[entry.id] = entry

    # -- queries ----------------------------------------------------------
    def list(self) -> list[ScheduleEntry]:
        return list(self._entries.values())

    def get(self, schedule_id: str) -> ScheduleEntry | None:
        return self._entries.get(schedule_id)

    @property
    def running(self) -> bool:
        return self._running

    # -- mutation ---------------------------------------------------------
    def add(
        self,
        workflow_id: str,
        interval_seconds: float,
        *,
        label: str = "",
        enabled: bool = True,
        first_delay_seconds: float | None = None,
    ) -> ScheduleEntry:
        interval = max(1.0, float(interval_seconds))
        delay = interval if first_delay_seconds is None else max(0.0, float(first_delay_seconds))
        entry = ScheduleEntry(
            id=uuid.uuid4().hex,
            workflow_id=workflow_id,
            interval_seconds=interval,
            label=label or workflow_id,
            enabled=enabled,
            next_run_at=_iso(_utcnow() + timedelta(seconds=delay)),
        )
        self._entries[entry.id] = entry
        self._persist()
        return entry

    def remove(self, schedule_id: str) -> bool:
        removed = self._entries.pop(schedule_id, None) is not None
        if removed:
            self._persist()
        return removed

    def set_enabled(self, schedule_id: str, enabled: bool) -> ScheduleEntry | None:
        entry = self._entries.get(schedule_id)
        if entry is None:
            return None
        entry.enabled = enabled
        if enabled and entry.next_run_at is None:
            entry.next_run_at = _iso(_utcnow())
        self._persist()
        return entry

    # -- lifecycle --------------------------------------------------------
    async def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self._running = True
        self._task = asyncio.ensure_future(self._loop())

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _loop(self) -> None:
        while self._running:
            try:
                await self._tick()
            except Exception as exc:  # noqa: BLE001 - the loop must keep running
                self.logger.warning("Scheduler tick failed: %s", exc)
            await asyncio.sleep(self.tick_seconds)

    async def _tick(self) -> None:
        now = _utcnow()
        for entry in list(self._entries.values()):
            if not entry.enabled or entry.next_run_at is None:
                continue
            try:
                due = datetime.fromisoformat(entry.next_run_at)
            except ValueError:
                due = now
            if due > now:
                continue
            self._submit(entry)
            entry.last_run_at = _iso(now)
            entry.runs += 1
            entry.next_run_at = _iso(now + timedelta(seconds=entry.interval_seconds))
        self._persist()

    def _submit(self, entry: ScheduleEntry) -> None:
        workflow_id = entry.workflow_id

        async def factory(progress: Callable[[str], None]) -> dict:
            progress(f"Scheduled run of '{workflow_id}'.")
            return await self.runner(workflow_id, progress)

        self.jobs.submit(
            factory, kind="workflow", label=f"scheduled:{entry.label}", schedule_id=entry.id
        )
        self.logger.info("Submitted scheduled workflow '%s'.", workflow_id)

    def _persist(self) -> None:
        if self.store is not None:
            self.store.save(self.list())
